<script setup lang="ts">
/** Two numbered statements, the way they are quoted in court: by page and line. */
import { computed, ref } from 'vue'

const HALE = ['Q. When did you leave the harbour?', 'A. At half past nine. I drove straight home.', 'Q. Did you go back that evening?', 'A. No.', 'Q. Does your employer have a van?', 'A. A white one. Other people have keys too.', 'Q. Where was it that night?', 'A. I do not know.']
const LEE = ['Q. What did you see?', 'A. A white van by the gate on Pier 4.', 'Q. What time was that?', 'A. About ten past ten. I was taking the bins out.', 'Q. Did you know anyone there?', 'A. One of them was Marcus Hale.', 'Q. How do you know him?', 'A. He repaired our freezer in May.']
const FINDINGS = [
  { title: 'Where was Hale after ten?', text: 'Hale says he went home at half past nine and stayed there. Lee saw him on the pier at about ten past ten.', hale: [2, 4], lee: [4, 6] },
  { title: 'Who had the van?', text: 'Lee puts a white van at the gate. Hale’s employer has one, and several people have keys. No line says who drove it.', hale: [6, 8], lee: [2] },
  { title: 'How well does Lee know him?', text: 'Lee met him once, in May. Nothing says how much light there was, so that goes on the list of open questions.', hale: [], lee: [6, 8] },
]
const at = ref(0)
const now = computed(() => FINDINGS[at.value])
const cite = (name: string, lines: number[]) => lines.length ? `${name}, page 1, ${lines.length > 1 ? 'lines' : 'line'} ${lines.join(' and ')}` : ''
</script>

<template>
  <figure class="desk">
    <div v-for="[name, lines, marked] in ([['Marcus Hale', HALE, now.hale], ['Jordan Lee', LEE, now.lee]] as const)" :key="name" class="page">
      <p class="who">Statement of {{ name }}</p>
      <ol><li v-for="(line, i) in lines" :key="line"><mark v-if="(marked as readonly number[]).includes(i + 1)" :key="at">{{ line }}</mark><template v-else>{{ line }}</template></li></ol>
    </div>
    <figcaption>
      <div class="tabs" role="group" aria-label="Findings">
        <button v-for="(f, i) in FINDINGS" :key="f.title" type="button" :aria-pressed="at === i" @click="at = i">{{ f.title }}</button>
      </div>
      <div class="finding" aria-live="polite">
        <p>{{ now.text }}</p>
        <p class="cites"><span v-for="c in [cite('Hale', now.hale), cite('Lee', now.lee)].filter(Boolean)" :key="c">{{ c }}</span></p>
      </div>
    </figcaption>
  </figure>
</template>

<style scoped>
.desk { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: clamp(0.75rem, 2vw, 1.5rem); padding: clamp(1rem, 3vw, 2.25rem) clamp(1rem, 3vw, 2.25rem) 0; border-radius: var(--r-l); background: var(--bg-soft); }
.page { padding: clamp(1.1rem, 2.4vw, 2rem) clamp(0.9rem, 2vw, 1.75rem); background: var(--bg); box-shadow: 0 0 0 1px rgb(16 27 45 / 0.1), 0 10px 26px rgb(16 27 45 / 0.09); }
.who { margin: 0 0 1rem 2.4rem; font-weight: 600; }
ol { counter-reset: l; }
li { position: relative; counter-increment: l; padding: 0.22rem 0 0.22rem 2.4rem; line-height: 1.55; }
li::before { content: counter(l); position: absolute; left: 0; width: 1.4rem; text-align: right; color: var(--ink-2); font-size: 0.8125rem; line-height: 1.9; font-variant-numeric: tabular-nums; }
.page ol { border-left: 0; background: linear-gradient(var(--line), var(--line)) no-repeat 1.85rem 0 / 1px 100%; }
mark { background: linear-gradient(var(--mark), var(--mark)) no-repeat left / 100% 100%; animation: ink 0.5s var(--ease); }
@keyframes ink { from { background-size: 0% 100%; } }
figcaption { grid-column: 1 / -1; display: grid; grid-template-columns: minmax(0, 15rem) minmax(0, 1fr); gap: 1.25rem 2.5rem; padding-block: 0.75rem clamp(1.25rem, 3vw, 2rem); }
.tabs { display: grid; align-content: start; gap: 0.25rem; }
.tabs button { padding: 0.5rem 0.75rem; border: 0; border-radius: var(--r-m); background: none; text-align: left; font-weight: 500; color: var(--ink-2); }
.tabs button[aria-pressed="true"] { background: var(--bg); color: var(--ink); box-shadow: 0 0 0 1px var(--line); }
.finding { min-height: 7rem; font-size: 1.125rem; line-height: 1.5; }
.cites { display: flex; flex-wrap: wrap; gap: 0.25rem 1.25rem; margin-top: 0.6rem; font-size: 0.9375rem; color: var(--ink-2); }
@media (max-width: 46rem) {
  .desk { grid-template-columns: minmax(0, 1fr); }
  figcaption { grid-template-columns: minmax(0, 1fr); }
  .page { font-size: 0.9375rem; }
  .who { margin-bottom: 0.5rem; }
  li { padding-block: 0.1rem; }
}
</style>
