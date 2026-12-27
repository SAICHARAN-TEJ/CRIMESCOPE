<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AskPanel from './AskPanel.vue'
import ConnectionsView from './ConnectionsView.vue'
import EvidenceView from './EvidenceView.vue'
import ExpertsView from './ExpertsView.vue'
import Icon from './Icon.vue'
import NewCase from './NewCase.vue'
import ProgressView from './ProgressView.vue'
import ReportView from './ReportView.vue'
import ShareDialog from './ShareDialog.vue'
import WhatIfView from './WhatIfView.vue'
import { BRAND } from '@/brand'
import { isRunning, messageOf, useCases } from '@/store'
import type { CaseSource, CaseSummary } from '@/types'

const props = defineProps<{ source: CaseSource; base: string; demo?: boolean }>()
const cases = useCases()
const route = useRoute()
const router = useRouter()

const TABS = [['report', 'Report'], ['connections', 'Connections'], ['evidence', 'Evidence'], ['experts', 'Experts'], ['whatif', 'What if']] as const
type Tab = (typeof TABS)[number][0]

const tab = ref<Tab>('report')
const target = ref<{ quote: string; source: string } | null>(null)
const asking = ref(false)
const listOpen = ref(false)
const actionProblem = ref('')
const confirmDialog = ref<HTMLDialogElement>()
const shareDialog = ref<InstanceType<typeof ShareDialog>>()
const heading = ref<HTMLElement>()
const mine = computed(() => current.value?.mine !== false)

const current = computed(() => cases.current)
const result = computed(() => (cases.running ? null : current.value?.result))
const title = (c: { question: string; files: (string | { filename: string })[] }) => {
  const first = c.files[0]
  return c.question || (typeof first === 'string' ? first : first?.filename) || 'Untitled case'
}
const STATUS: Record<string, string> = { queued: 'Waiting', processing: 'Running', completed: '', partial: 'Incomplete', failed: 'Failed' }
const day = (c: CaseSummary) => new Date(c.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })

cases.use(props.source)
void cases.refresh()

watch(() => route.params.id, (id) => {
  tab.value = 'report'
  target.value = null
  asking.value = listOpen.value = false
  actionProblem.value = ''
  if (typeof id === 'string' && id) void cases.open(id)
  else cases.close()
}, { immediate: true })
// Running again replaces the evidence, so everything opened from it starts over.
watch(() => cases.running, (now) => { if (now) { asking.value = false; target.value = null; tab.value = 'report' } })
onBeforeUnmount(cases.close)

function showQuote(quote: string, source: string) {
  target.value = { quote, source }
  tab.value = 'evidence'
}

function moveTab(e: KeyboardEvent) {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
  if (!step) return
  const i = TABS.findIndex(([t]) => t === tab.value)
  tab.value = TABS[(i + step + TABS.length) % TABS.length][0]
  void nextTick(() => document.getElementById(`tab-${tab.value}`)?.focus())
}

async function act(work: () => Promise<void>) {
  actionProblem.value = ''
  try {
    await work()
  } catch (e) {
    actionProblem.value = messageOf(e)
  }
}
const remove = () => act(async () => {
  confirmDialog.value?.close()
  await cases.remove()
  await router.push(props.base)
})
</script>

<template>
  <div class="workspace" :class="{ asking }">
    <div v-if="listOpen" class="shade" @click="listOpen = false" />
    <nav class="sidebar" :class="{ open: listOpen }" aria-label="Cases">
      <header>
        <router-link to="/" class="brand">{{ BRAND }}</router-link>
        <button type="button" class="icon-btn only-narrow" aria-label="Close list" @click="listOpen = false"><Icon name="close" /></button>
      </header>
      <router-link v-if="!demo" :to="base" class="btn new"><Icon name="plus" :size="18" />New case</router-link>
      <p v-if="cases.listProblem" class="note bad small" role="alert">{{ cases.listProblem }}</p>
      <ul class="list">
        <li v-for="c in cases.cases" :key="c.job_id">
          <router-link :to="`${base}/${c.job_id}`" active-class="here">
            <span class="title">{{ title(c) }}</span>
            <span class="small soft"><span v-if="isRunning(c.status)" class="pulse" />{{ STATUS[c.status] || day(c) }}</span>
          </router-link>
        </li>
      </ul>
      <footer><slot name="account" /></footer>
    </nav>

    <main>
      <div class="bar only-narrow">
        <button type="button" class="icon-btn" aria-label="Show cases" @click="listOpen = true"><Icon name="sidebar" /></button>
      </div>

      <p v-if="cases.problem" class="note bad page" role="alert">{{ cases.problem }}</p>
      <p v-else-if="cases.loading" class="soft page" role="status">Opening the case</p>

      <div v-else-if="current" class="page">
        <header class="head">
          <h1 ref="heading">{{ title(current) }}</h1>
          <div class="actions">
            <button v-if="result?.entities.length || result?.report" class="btn" :aria-expanded="asking" @click="asking = !asking"><Icon name="chat" :size="18" />Ask</button>
            <button v-if="result?.report && !demo" class="btn" @click="act(() => cases.api().download(current!.job_id))">Word file</button>
            <button v-if="mine && !demo" class="btn" @click="shareDialog?.open()">Share</button>
            <button v-if="mine && !cases.running && current.status !== 'completed'" class="btn primary" @click="act(cases.retry)">Run again</button>
            <button v-if="mine && !cases.running && !demo" class="btn danger" @click="confirmDialog?.showModal()">Delete</button>
          </div>
        </header>
        <p v-if="!mine" class="soft">Shared by {{ current.owner }}</p>
        <p v-if="actionProblem" class="note bad" role="alert">{{ actionProblem }}</p>

        <ProgressView v-if="cases.running" />

        <template v-else>
          <div v-if="current.status === 'failed'" class="note bad">
            <strong>This case could not be analysed.</strong>
            <p>{{ current.error || result?.warnings[0] }}</p>
          </div>
          <details v-else-if="result?.warnings.length" class="note warn">
            <summary><strong>Parts of this case are missing</strong></summary>
            <ul><li v-for="w in result.warnings" :key="w">{{ w }}</li></ul>
          </details>

          <template v-if="result && (result.report || result.entities.length)">
            <div class="segments" role="tablist" aria-label="Case" @keydown="moveTab">
              <button v-for="[id, label] in TABS" :id="`tab-${id}`" :key="id" type="button" role="tab" aria-controls="panel"
                :aria-selected="tab === id" :tabindex="tab === id ? 0 : -1" @click="tab = id">{{ label }}</button>
            </div>
            <div id="panel" role="tabpanel" :aria-labelledby="`tab-${tab}`">
              <ReportView v-if="tab === 'report'" :result="result" @show="showQuote" />
              <ConnectionsView v-else-if="tab === 'connections'" :result="result" @show="showQuote" />
              <EvidenceView v-else-if="tab === 'evidence'" :files="result.evidence" :target="target" />
              <ExpertsView v-else-if="tab === 'experts'" :perspectives="result.perspectives" />
              <WhatIfView v-else />
            </div>
          </template>
          <ul v-else-if="result?.evidence.length" class="rows">
            <li v-for="f in result.evidence" :key="f.filename"><strong>{{ f.filename }}</strong> <span class="soft">{{ f.error }}</span></li>
          </ul>
        </template>
      </div>

      <div v-else class="page">
        <slot name="empty"><NewCase @started="(id) => router.push(`${base}/${id}`)" /></slot>
      </div>
    </main>

    <div v-if="asking && current" class="side"><AskPanel :key="current.job_id" @close="asking = false" /></div>

    <ShareDialog v-if="!demo" ref="shareDialog" />
    <dialog ref="confirmDialog" aria-labelledby="delete-title">
      <div class="stack">
        <h2 id="delete-title">Delete this case?</h2>
        <p>The evidence files, report, connections and questions are deleted for good.</p>
        <div class="actions">
          <button class="btn danger" @click="remove">Delete case</button>
          <button class="btn" @click="confirmDialog?.close()">Keep it</button>
        </div>
      </div>
    </dialog>
  </div>
</template>

<style scoped>
.workspace { display: grid; grid-template-columns: 17rem minmax(0, 1fr); height: 100%; min-height: 0; }
.workspace.asking { grid-template-columns: 17rem minmax(0, 1fr) 24rem; }
.sidebar { display: flex; flex-direction: column; gap: 0.75rem; padding: 1rem 0.75rem; background: var(--bg-soft); min-height: 0; }
.sidebar header { display: flex; align-items: center; justify-content: space-between; padding: 0.25rem 0.6rem; }
.brand { font: 600 1.0625rem/1.5 var(--font-display); color: var(--ink); }
.new { width: 100%; }
.list { flex: 1; min-height: 0; overflow: auto; display: grid; align-content: start; gap: 2px; margin-top: 0.5rem; }
.list a { display: grid; gap: 0.1rem; padding: 0.55rem 0.7rem; border-radius: var(--r-m); color: var(--ink); }
.list a:hover { background: color-mix(in srgb, var(--bg-press) 60%, transparent); text-decoration: none; }
.list a.here { background: var(--bg-press); }
.list .title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.9375rem; }
.pulse { display: inline-block; width: 0.5rem; height: 0.5rem; margin-right: 0.4rem; border-radius: 50%; background: var(--blue); }
main { min-width: 0; overflow: auto; }
.page { width: min(60rem, 100%); margin: 0 auto; padding: 2.5rem clamp(1.25rem, 4vw, 3rem) 5rem; display: grid; gap: 1.75rem; justify-items: start; }
.page > * { max-width: 100%; }
#panel, .head { width: 100%; min-width: 0; }
p.note.page { display: block; margin-top: 2.5rem; padding: 0.8rem 1rem; }
.head { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 1rem 2rem; }
.head h1 { flex: 1 1 20rem; max-width: 26ch; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.side { min-height: 0; border-left: 1px solid var(--line); }
summary { cursor: pointer; }
.only-narrow { display: none; }
@media (max-width: 75rem) {
  .workspace.asking { grid-template-columns: 17rem minmax(0, 1fr); }
  .side { position: fixed; inset: 0 0 0 auto; z-index: 20; width: min(24rem, 100vw); box-shadow: var(--shadow); }
}
@media (max-width: 48rem) {
  .workspace, .workspace.asking { grid-template-columns: minmax(0, 1fr); }
  .only-narrow { display: grid; }
  .bar { position: sticky; top: 0; z-index: 5; padding: 0.4rem 0.6rem; background: var(--bg); }
  .page { padding-top: 0.75rem; }
  .sidebar { position: fixed; inset: 0 auto 0 0; z-index: 30; width: min(19rem, 86vw); visibility: hidden; transform: translateX(-100%); transition: transform 0.25s var(--ease), visibility 0.25s; }
  .sidebar.open { visibility: visible; transform: none; box-shadow: var(--shadow); }
  .shade { position: fixed; inset: 0; z-index: 25; background: rgb(0 0 0 / 0.35); }
  h1 { font-size: 1.625rem; }
}
</style>
