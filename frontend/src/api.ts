/** Talks to the CrimeScope API. The access token lives in memory only. */
import { ref } from 'vue'
import { API_BASE_URL } from '@/config'
import { watchCase } from '@/live'
import type { CaseSource } from '@/types'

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
    throw new ApiError('CrimeScope cannot be reached. Check your connection and try again.', 0)
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (response.ok && data !== null) return data
  const detail = data?.detail
  if (Array.isArray(detail)) throw new ApiError(detail[0]?.msg ?? 'Some fields are not valid.', response.status)
  // A page instead of an answer means there is no API at this address.
  throw new ApiError(typeof detail === 'string' ? detail : 'CrimeScope is not available right now.', response.status)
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
  addPerson: (username: string, password: string) => call('POST', '/auth/users', { username, password }),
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
  people: async (id) => (await call<{ personas: any[] }>('POST', `/analysis/${id}/personas`)).personas,
  ask: (id, message, conversation_id, persona_id) =>
    call('POST', '/chat', { job_id: id, message, conversation_id, persona_id }),
  whatIf: async (id, hypothesis) =>
    (await call<{ scenario_id: string }>('POST', '/scenario', { job_id: id, hypothesis })).scenario_id,
  whatIfResult: (id) => call('GET', `/scenario/${id}`),
  watch: (id, onEvent, onProblem) => watchCase(id, () => token, resume, onEvent, onProblem),
}
