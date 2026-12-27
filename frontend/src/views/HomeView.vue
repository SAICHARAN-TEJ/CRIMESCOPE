<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { BRAND } from '@/brand'
import { RESULT, SECTIONS } from '@/demo/case'
import { findQuote, splitAtQuote } from '@/quotes'
import DataMap from '@/site/DataMap.vue'

const clash = RESULT.contradictions[0]
const CLAIMS = [
  { claim: 'Marcus Hale was on the pier after ten.', quote: 'One of them was Marcus Hale.', source: SECTIONS[0].source },
  { claim: 'He says he had already gone home.', quote: clash.first.quote, source: clash.first.source },
  { claim: 'His employer’s van was there when the boat left.', quote: 'White van, plate KT19 WRE, enters by the east gate.', source: SECTIONS[2].source },
  { claim: 'The camera does not show who it was.', quote: 'Their faces are not visible.', source: SECTIONS[3].source },
]
const chosen = ref(0)
const page = ref<HTMLElement>()
const section = computed(() => SECTIONS[findQuote(SECTIONS, CLAIMS[chosen.value].quote, CLAIMS[chosen.value].source)])
const parts = computed(() => splitAtQuote(section.value.text, CLAIMS[chosen.value].quote))

async function choose(i: number) {
  chosen.value = i
  await nextTick()
  const mark = page.value?.querySelector('mark')
  if (page.value && mark) page.value.scrollTop = mark.offsetTop - page.value.clientHeight / 2
}

onMounted(() => choose(0)) // on a phone the marked words start below the edge of the page

const STEPS = [
  ['Read', 'Statements, scans, logs, photos and video become text. Each file gets a fingerprint when it arrives, so you can show later that it has not changed.'],
  ['Connect', 'Three independent readers look for people, places, vehicles and events. Only what at least two of them find is kept.'],
  ['Question', 'Five expert points of view look for weak spots, from witness reliability to what a defence lawyer would say.'],
  ['Check', 'Every quote is looked up in the original evidence, word for word. Statements that cannot both be true are placed side by side.'],
]
</script>

<template>
  <div class="home">
    <section class="hero">
      <h1>Every finding shows you where it came from.</h1>
      <div class="intro">
        <p>{{ BRAND }} reads the evidence of a case and works out who, where and when. Pick a finding below to see the words behind it.</p>
        <router-link to="/demo" class="btn primary large">Open the demo case</router-link>
      </div>

      <div class="proof">
        <div class="claims" role="group" aria-label="Findings">
          <button v-for="(c, i) in CLAIMS" :key="c.claim" type="button" :aria-pressed="chosen === i" @click="choose(i)">{{ c.claim }}</button>
        </div>
        <figure>
          <figcaption>{{ section.source }}</figcaption>
          <div ref="page" class="paper" aria-live="polite">{{ parts[0] }}<mark :key="chosen">{{ parts[1] }}</mark>{{ parts[2] }}</div>
        </figure>
      </div>
    </section>

    <section class="steps">
      <h2>How a case is worked through</h2>
      <ol>
        <li v-for="[name, text] in STEPS" :key="name"><h3>{{ name }}</h3><p>{{ text }}</p></li>
      </ol>
    </section>

    <section class="own">
      <h2>It comes to your evidence, not the other way round</h2>
      <p>Install it on your own server. With local AI, statements, photos and video are read on your hardware, and nothing in there can reach the internet. We never see a case.</p>
      <DataMap />
      <p><router-link to="/security">What is stored, what leaves, and how to check it</router-link></p>
    </section>

    <section class="limits">
      <h2>It never says who is guilty</h2>
      <div>
        <p>{{ BRAND }} lists what the evidence states, what it only suggests, and what is still missing. Quotes it cannot find are marked as not found. If a file could not be read, the report says so.</p>
        <p>AI can be wrong. Treat every finding as a lead to check, not as proof.</p>
      </div>
    </section>

    <section class="who">
      <h2>Made for people who must show their sources</h2>
      <ul class="rows">
        <li><router-link to="/law-firms">Law firms</router-link><p>Find where the accounts in a new file do not match, without sending client documents away.</p></li>
        <li><router-link to="/investigators">Private investigators</router-link><p>Turn statements, logs and video into a timeline that a client can check line by line.</p></li>
        <li><router-link to="/insurance">Claims investigation</router-link><p>Put what was claimed next to what was recorded, and keep claim files in-house.</p></li>
      </ul>
    </section>

    <section class="start">
      <h2>Free for up to 3 people</h2>
      <p>The analysis is the same in every plan. Larger teams pay for sharing, reports and proof of who did what.</p>
      <router-link to="/install" class="btn primary large">Install it</router-link>
      <router-link to="/pricing" class="btn large">See prices</router-link>
    </section>
  </div>
</template>

<style scoped>
.home > section { width: min(76rem, 100%); margin-inline: auto; padding-inline: var(--side); }

.hero { padding-block: clamp(3rem, 9vh, 6.5rem) clamp(4rem, 10vh, 7rem); }
.hero h1 { max-width: 15ch; font-size: clamp(2.75rem, 7.2vw, 5.5rem); line-height: 1.02; letter-spacing: -0.035em; }
.intro { display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: 1.5rem 3rem; margin-top: 1.75rem; }
.intro p { max-width: 36rem; font-size: 1.3125rem; line-height: 1.45; letter-spacing: -0.012em; color: var(--ink-2); }

.proof { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); margin-top: clamp(2.5rem, 6vh, 4rem); border-radius: 28px; background: var(--bg-soft); overflow: hidden; }
.claims { display: flex; flex-direction: column; justify-content: center; padding: clamp(1rem, 3vw, 2.5rem); }
.claims button { padding: 1.05rem 0; border: 0; border-top: 1px solid var(--line); background: none; text-align: left; font: 600 1.25rem/1.35 var(--font-display); letter-spacing: -0.014em; color: var(--ink-2); transition: color 0.2s var(--ease); }
.claims button:first-child { border-top: 0; }
.claims button:hover, .claims button[aria-pressed="true"] { color: var(--ink); }
figure { padding: clamp(1rem, 3vw, 2.5rem) clamp(1rem, 3vw, 2.5rem) 0 0; }
figcaption { margin-bottom: 0.6rem; font-size: 0.875rem; color: var(--ink-2); }
.paper { position: relative; height: 24rem; overflow: auto; padding: clamp(1.5rem, 3.5vw, 3rem); border-radius: 6px 6px 0 0; background: var(--bg); box-shadow: 0 0 0 0.5px rgb(0 0 0 / 0.12), 0 20px 50px rgb(0 0 0 / 0.12); font-size: 1.0625rem; line-height: 1.8; white-space: pre-wrap; }
.paper mark { background: linear-gradient(var(--mark), var(--mark)) no-repeat left / 100% 100%; animation: ink 0.55s var(--ease); }
@keyframes ink { from { background-size: 0% 100%; } }

.steps, .own, .limits, .who, .start { padding-block: clamp(3rem, 8vh, 5.5rem); }
section > h2 { font-size: clamp(1.75rem, 3.6vw, 2.75rem); line-height: 1.1; letter-spacing: -0.026em; }
.steps ol { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 2.5rem; margin-top: 2.5rem; }
.steps h3 { font-size: 1.3125rem; margin-bottom: 0.5rem; }
.steps p { color: var(--ink-2); }
.limits, .who { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 1.5rem 3rem; }
.limits > div { display: grid; gap: 1.1rem; max-width: 38rem; font-size: 1.1875rem; line-height: 1.5; letter-spacing: -0.01em; }

.own > h2 { max-width: 20ch; }
.own > p { max-width: 40rem; margin-top: 1.25rem; font-size: 1.1875rem; line-height: 1.5; }
.own :deep(.map) { margin-top: 2.5rem; }
.who a { font: 600 1.3125rem/1.3 var(--font-display); letter-spacing: -0.014em; }
.who p { margin-top: 0.25rem; color: var(--ink-2); }
.start p { max-width: 36rem; margin-block: 1rem 1.75rem; font-size: 1.1875rem; line-height: 1.5; }
.start .btn { margin-right: 0.6rem; }

@media (max-width: 56rem) {
  .steps ol { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .proof { grid-template-columns: minmax(0, 1fr); }
  figure { padding: 0 1rem; }
  .paper { height: 19rem; }
  .limits, .who { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 32rem) { .steps ol { grid-template-columns: minmax(0, 1fr); gap: 1.75rem; } }
</style>
