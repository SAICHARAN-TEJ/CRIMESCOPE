import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import type { CaseDetail, CaseEvent, CaseSource, CaseSummary, Section, Stage } from '@/types'

export const STAGES: [string, string][] = [
  ['ingest', 'Receive files'],
  ['triage', 'Sort files'],
  ['extract', 'Read evidence'],
  ['understand', 'Find people, places and events'],
  ['connect', 'Connect them'],
  ['challenge', 'Ask the experts'],
  ['verify', 'Check every quote'],
  ['report', 'Write the report'],
]

export interface FileProgress { name: string; detail: string; failed: boolean; current?: number; total?: number }

export const isRunning = (status?: string) => status === 'queued' || status === 'processing'
export const messageOf = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Try again.')

export const useCases = defineStore('cases', () => {
  let source: CaseSource
  let stopWatching: (() => void) | null = null
  let opened = 0 // answers that arrive after another case was opened are ignored

  const cases = ref<CaseSummary[]>([])
  const listProblem = ref('')
  const current = shallowRef<CaseDetail | null>(null)
  const loading = ref(false)
  const problem = ref('')
  const liveProblem = ref('')
  const stages = ref<Record<string, Stage>>({})
  const files = ref<Record<string, FileProgress>>({})
  const sections = shallowRef<Section[] | null>(null)

  const running = computed(() => isRunning(current.value?.status))
  const api = () => source

  function use(s: CaseSource) {
    close()
    source = s
    cases.value = []
    listProblem.value = ''
  }

  function close() {
    opened++
    stopWatching?.()
    stopWatching = null
    current.value = null
    problem.value = liveProblem.value = ''
    loading.value = false
    stages.value = {}
    files.value = {}
    sections.value = null
  }

  async function refresh() {
    try {
      cases.value = await source.list()
      listProblem.value = ''
    } catch (e) {
      listProblem.value = messageOf(e)
    }
  }

  function apply({ event, data }: CaseEvent, id: string) {
    if (event === 'STAGE_UPDATE') {
      stages.value = { ...stages.value, [data.stage]: data as Stage }
      if (current.value?.status === 'queued') current.value = { ...current.value, status: 'processing' }
    } else if (event === 'DECOMP_UPDATE') {
      files.value = {
        ...files.value,
        [data.evidence_id]: {
          name: data.filename, detail: data.detail, failed: data.state === 'failed',
          current: data.progress?.current, total: data.progress?.total,
        },
      }
    } else if (event === 'PIPELINE_COMPLETE') {
      void open(id, true)
      void refresh()
    }
  }

  async function open(id: string, keep = false) {
    if (!keep) close()
    const ticket = ++opened
    stopWatching?.()
    stopWatching = null
    loading.value = !keep
    try {
      const detail = await source.get(id)
      if (ticket !== opened) return
      current.value = detail
      if (isRunning(detail.status)) {
        stopWatching = source.watch(id, (e) => apply(e, id), (m) => (liveProblem.value = m))
      } else {
        for (const s of detail.result?.stages ?? []) stages.value[s.stage] = s
        liveProblem.value = ''
      }
    } catch (e) {
      if (ticket === opened) problem.value = messageOf(e)
    } finally {
      if (ticket === opened) loading.value = false
    }
  }

  async function loadSections() {
    if (sections.value || !current.value) return
    const ticket = opened
    const found = await source.evidence(current.value.job_id)
    if (ticket === opened) sections.value = found
  }

  async function retry() {
    if (!current.value) return
    const id = current.value.job_id
    await source.retry(id)
    await Promise.all([open(id), refresh()])
  }

  async function remove() {
    if (!current.value) return
    await source.remove(current.value.job_id)
    close()
    await refresh()
  }

  async function setShared(work: Promise<void>, change: (names: string[]) => string[]) {
    const id = current.value?.job_id
    await work
    if (current.value && current.value.job_id === id) {
      current.value = { ...current.value, shared_with: change(current.value.shared_with ?? []) }
    }
  }
  const share = (name: string) =>
    setShared(source.share(current.value!.job_id, name), (all) => [...new Set([...all, name])].sort())
  const unshare = (name: string) =>
    setShared(source.unshare(current.value!.job_id, name), (all) => all.filter((n) => n !== name))

  return {
    cases, listProblem, current, loading, problem, liveProblem, stages, files, sections, running,
    api, use, close, refresh, open, loadSections, retry, remove, share, unshare,
  }
})
