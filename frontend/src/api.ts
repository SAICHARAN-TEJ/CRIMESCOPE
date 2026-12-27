/** Talks to the CrimeScope API. The access token lives in memory only. */
import { ref } from 'vue'
import { API_BASE_URL } from '@/config'
import { watchCase } from '@/live'
import type { Activity, CaseSource, Team } from '@/types'

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

interface Token { access_token: string; expires_in: number }

let token = ''
let refreshing: Promise<boolean> | null = null

export const account = ref<{ username: string; isAdmin: boolean } | null>(null)

function useToken(t: Token) {
  token = t.access_token
  const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
  const claims = JSON.parse(atob(part))
  account.value = { username: claims.sub, isAdmin: claims.is_admin === true }
}

function forget() {
  token = ''
  account.value = null
}

async function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_BASE_URL + path, {
      method,
      credentials: 'include',
      headers: {
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('The server cannot be reached. Check your connection and try again.', 0)
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (response.ok && data !== null) return data
  const detail = data?.detail
  if (Array.isArray(detail)) throw new ApiError(detail[0]?.msg ?? 'Some fields are not valid.', response.status)
  // A page instead of an answer means there is no API at this address.
  throw new ApiError(typeof detail === 'string' ? detail : 'The service is not available right now.', response.status)
}

/** Uses the session cookie to get a new access token. Many callers share one request. */
export function resume(): Promise<boolean> {
  refreshing ??= send<Token>('POST', '/auth/refresh')
    .then((t) => { useToken(t); return true })
    .catch((e) => {
      if (e instanceof ApiError && e.status === 401) forget()
      return false
    })
    .finally(() => { refreshing = null })
  return refreshing
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  try {
    return await send<T>(method, path, body)
  } catch (e) {
    if (e instanceof ApiError && e.status === 401 && (await resume())) return send<T>(method, path, body)
    throw e
  }
}

export const auth = {
  config: () => send<{ signup: boolean }>('GET', '/auth/config'),
  async signIn(username: string, password: string) {
    useToken(await send<Token>('POST', '/auth/token', { username, password }))
  },
  async signUp(username: string, password: string) {
    useToken(await send<Token>('POST', '/auth/register', { username, password }))
  },
  async signOut() {
    await send('POST', '/auth/logout')
    forget()
  },
  async changePassword(current_password: string, new_password: string) {
    useToken(await call<Token>('POST', '/auth/password', { current_password, new_password }))
  },
  addPerson: (username: string, password: string, is_admin: boolean) =>
    call('POST', '/auth/users', { username, password, is_admin }),
}

export const team = {
  get: () => call<Team>('GET', '/team'),
  remove: (username: string) => call('DELETE', `/team/${encodeURIComponent(username)}`),
  activity: async (before?: number) =>
    (await call<{ rows: Activity[] }>('GET', `/team/activity${before ? `?before=${before}` : ''}`)).rows,
  check: () => call<{ rows: number; intact: boolean; broken_at: string | null; latest_seal: string }>('GET', '/team/activity/check'),
  export: () => save('/team/activity.csv', 'activity.csv'),
}

/** A link cannot carry the access token, so the file is fetched first and then saved. */
async function save(path: string, name: string) {
  const get = () => fetch(API_BASE_URL + path, { credentials: 'include', headers: { Authorization: `Bearer ${token}` } })
  let response = await get().catch(() => null)
  if (response?.status === 401 && (await resume())) response = await get().catch(() => null)
  if (!response?.ok) {
    const detail = (await response?.json().catch(() => null))?.detail
    throw new ApiError(typeof detail === 'string' ? detail : 'The file could not be downloaded.', response?.status ?? 0)
  }
  const link = document.createElement('a')
  link.href = URL.createObjectURL(await response.blob())
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}

/** Sends one file straight to storage. fetch cannot report upload progress, XHR can. */
function upload(url: string, fields: Record<string, string>, file: File, progress: (p: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const form = new FormData()
    for (const [k, v] of Object.entries(fields)) form.append(k, v)
    form.append('file', file)
    const xhr = new XMLHttpRequest()
    const fail = () => reject(new ApiError(`${file.name} could not be uploaded.`, xhr.status))
    xhr.upload.onprogress = (e) => e.lengthComputable && progress(Math.round((e.loaded / e.total) * 100))
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : fail())
    xhr.onerror = fail
    xhr.open('POST', url)
    xhr.send(form)
  })
}

export const apiSource: CaseSource = {
  list: async () => (await call<{ cases: any[] }>('GET', '/analysis')).cases,
  get: (id) => call('GET', `/analysis/${id}`),
  evidence: async (id) => (await call<{ sections: any[] }>('GET', `/analysis/${id}/evidence`)).sections,
  async start(files, question, progress) {
    const uploaded = []
    for (const file of files) {
      const content_type = file.type || 'application/octet-stream'
      const form = await call<{ upload_url: string; fields: Record<string, string>; object_key: string }>(
        'POST', '/upload/presign', { filename: file.name, content_type, file_size: file.size },
      )
      await upload(form.upload_url, form.fields, file, (p) => progress(file.name, p))
      progress(file.name, 100)
      uploaded.push({ object_key: form.object_key, filename: file.name, content_type })
    }
    return (await call<{ job_id: string }>('POST', '/analysis/start', { files: uploaded, question })).job_id
  },
  retry: (id) => call('POST', `/analysis/${id}/retry`),
  remove: (id) => call('DELETE', `/analysis/${id}`),
  share: (id, username) => call('POST', `/analysis/${id}/share`, { username }),
  unshare: (id, username) => call('DELETE', `/analysis/${id}/share/${encodeURIComponent(username)}`),
  download: (id) => save(`/analysis/${id}/report.docx`, `case-${id.slice(0, 8)}.docx`),
  people: async (id) => (await call<{ personas: any[] }>('POST', `/analysis/${id}/personas`)).personas,
  ask: (id, message, conversation_id, persona_id) =>
    call('POST', '/chat', { job_id: id, message, conversation_id, persona_id }),
  whatIf: async (id, hypothesis) =>
    (await call<{ scenario_id: string }>('POST', '/scenario', { job_id: id, hypothesis })).scenario_id,
  whatIfResult: (id) => call('GET', `/scenario/${id}`),
  watch: (id, onEvent, onProblem) => watchCase(id, () => token, resume, onEvent, onProblem),
}
