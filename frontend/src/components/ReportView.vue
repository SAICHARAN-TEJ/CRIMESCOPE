<script setup lang="ts">
import { computed } from 'vue'
import Quote from './Quote.vue'
import type { CaseResult } from '@/types'

const props = defineProps<{ result: CaseResult }>()
const emit = defineEmits<{ show: [quote: string, source: string] }>()
const report = computed(() => props.result.report)
</script>

<template>
  <article class="report">
    <p v-if="!report" class="note">There is no written report for this case. The connections and evidence are still available.</p>
    <p v-else class="prose summary">{{ report.summary }}</p>

    <section v-if="result.contradictions.length">
      <h2>Contradictions</h2>
      <ul class="rows">
        <li v-for="c in result.contradictions" :key="c.topic + c.first.quote">
          <h3>{{ c.topic }}</h3>
          <p class="prose">{{ c.explanation }}</p>
          <div class="versus">
            <Quote :quote="c.first.quote" :source="c.first.source" @show="emit('show', c.first.quote, c.first.source)" />
            <Quote :quote="c.second.quote" :source="c.second.source" @show="emit('show', c.second.quote, c.second.source)" />
          </div>
        </li>
      </ul>
    </section>

    <section v-if="report?.key_findings.length">
      <h2>Findings</h2>
      <ul class="rows">
        <li v-for="f in report.key_findings" :key="f.finding">
          <p class="prose">{{ f.finding }}</p>
          <Quote :quote="f.quote" :source="f.source" :found="f.verified" @show="emit('show', f.quote, f.source)" />
        </li>
      </ul>
    </section>

    <section v-if="report?.timeline.length">
      <h2>Timeline</h2>
      <ol class="timeline">
        <li v-for="(t, i) in report.timeline" :key="i">
          <span class="num time">{{ t.time || 'Unknown' }}</span>
          <div><p>{{ t.event }}</p><p class="small soft">{{ t.source.replace(/^\[?Source:\s*|\]$/g, '') }}</p></div>
        </li>
      </ol>
    </section>

    <div v-if="report" class="pair">
      <section v-if="report.evidence_gaps.length">
        <h2>Still unknown</h2>
        <ul class="plain"><li v-for="g in report.evidence_gaps" :key="g">{{ g }}</li></ul>
      </section>
      <section v-if="report.recommended_actions.length">
        <h2>Next steps</h2>
        <ul class="plain"><li v-for="a in report.recommended_actions" :key="a">{{ a }}</li></ul>
      </section>
    </div>
  </article>
</template>

<style scoped>
.report { display: grid; gap: 2.75rem; }
.summary { font-size: 1.1875rem; line-height: 1.55; letter-spacing: -0.012em; }
section > h2 { margin-bottom: 1rem; }
.versus { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(18rem, 100%), 1fr)); gap: 0.5rem 2rem; margin-top: 0.35rem; }
.timeline li { display: grid; grid-template-columns: 6.5rem 1fr; gap: 1rem; padding: 0.7rem 0; border-top: 1px solid var(--line); }
.timeline li:first-child { border-top: 0; padding-top: 0; }
.time { font-weight: 600; overflow-wrap: anywhere; }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(18rem, 100%), 1fr)); gap: 2.75rem; }
.plain { display: grid; gap: 0.7rem; }
@media (max-width: 34rem) { .timeline li { grid-template-columns: 1fr; gap: 0.15rem; } }
</style>
