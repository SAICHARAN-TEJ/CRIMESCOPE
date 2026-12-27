<script setup lang="ts">
import { computed } from 'vue'
import Icon from './Icon.vue'
import { STAGES, useCases } from '@/store'

const cases = useCases()
const rows = computed(() =>
  STAGES.map(([id, label]) => {
    const stage = cases.stages[id]
    return { id, label, state: stage?.state ?? 'QUEUED', detail: stage?.detail ?? '' }
  }),
)
const now = computed(() => rows.value.find((r) => r.state === 'ACTIVE'))
</script>

<template>
  <section class="stack progress" aria-label="Progress">
    <p class="lead" role="status">{{ now ? now.label : 'Waiting for a free place in the queue' }}</p>
    <p class="soft">You can leave this page. The case keeps running and will be in your list.</p>
    <p v-if="cases.liveProblem" class="note warn" role="alert">{{ cases.liveProblem }}</p>
    <ol>
      <li v-for="row in rows" :key="row.id" :class="row.state.toLowerCase()">
        <span class="dot"><Icon v-if="row.state === 'COMPLETED'" name="check" :size="14" /><Icon v-else-if="row.state === 'FAILED'" name="close" :size="13" /></span>
        <div>
          <p>{{ row.label }}</p>
          <p v-if="row.detail && row.state !== 'QUEUED'" class="small soft">{{ row.detail }}</p>
          <ul v-if="row.id === 'extract' && Object.keys(cases.files).length" class="files small">
            <li v-for="(f, id) in cases.files" :key="id">
              <span>{{ f.name }}</span>
              <span :class="f.failed ? 'failed-text' : 'soft'" class="num">{{ f.detail }}</span>
            </li>
          </ul>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.progress { width: 100%; }
.lead { font: 600 1.375rem/1.25 var(--font-display); letter-spacing: -0.016em; }
ol { width: 100%; margin-top: 0.75rem; }
ol > li { position: relative; display: grid; grid-template-columns: 1.5rem 1fr; gap: 0.9rem; padding-bottom: 1.35rem; color: var(--ink-2); }
ol > li:not(:last-child)::before { content: ''; position: absolute; left: calc(0.75rem - 0.5px); top: 1.6rem; bottom: 0.1rem; width: 1px; background: var(--line); }
.dot { display: grid; place-items: center; width: 1.5rem; height: 1.5rem; border-radius: 50%; border: 1.5px solid var(--line); }
.active, .completed, .failed { color: var(--ink); }
.active > div > p:first-child { font-weight: 600; }
.completed .dot { background: var(--ink); border-color: var(--ink); color: var(--bg); }
.failed .dot { background: var(--red); border-color: var(--red); color: var(--bg); }
.active .dot { border-color: var(--blue); border-right-color: transparent; animation: turn 0.9s linear infinite; }
.skipped .dot { border-style: dashed; }
@keyframes turn { to { transform: rotate(1turn); } }
.files { display: grid; gap: 0.3rem; margin-top: 0.5rem; max-width: 34rem; color: var(--ink); }
.files li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0 1rem; }
.failed-text { color: var(--red); }
</style>
