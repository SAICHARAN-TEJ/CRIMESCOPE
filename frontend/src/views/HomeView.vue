<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { RESULT, SECTIONS } from '@/demo/case'
import { findQuote, splitAtQuote } from '@/quotes'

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

const STEPS = [
  ['Read', 'Statements, scans, logs, photos and video become text. Each file gets a fingerprint when it arrives, so you can show later that it has not changed.'],
  ['Connect', 'Three independent readers look for people, places, vehicles and events. Only what at least two of them find is kept.'],
  ['Question', 'Five expert points of view look for weak spots, from witness reliability to what a defence lawyer would say.'],
  ['Check', 'Every quote is looked up in the original evidence, word for word. Statements that cannot both be true are placed side by side.'],
]
</script>

<template>
  <div class="home">
    <header class="top">
      <router-link to="/" class="brand">CrimeScope</router-link>
      <nav aria-label="Main">
        <router-link to="/demo">Demo case</router-link>
        <router-link to="/app" class="btn">Sign in</router-link>
      </nav>
    </header>

    <main>
      <section class="hero">
        <h1>Every finding shows you where it came from.</h1>
        <div class="intro">
          <p>CrimeScope reads the evidence of a case and works out who, where and when. Pick a finding below to see the words behind it.</p>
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

      <section class="limits">
        <h2>It never says who is guilty.</h2>
        <div>
          <p>CrimeScope lists what the evidence states, what it only suggests, and what is still missing. Quotes it cannot find are marked as not found. If a file could not be read, the report says so.</p>
          <p>AI can be wrong. Treat every finding as a lead to check, not as proof.</p>
        </div>
      </section>

      <section class="yours">
        <h2>Your evidence stays in your hands</h2>
        <div>
          <p>You run CrimeScope on your own server. Files, reports and questions are private to your account, and deleting a case deletes all of it.</p>
          <p>To be analysed, the text and pictures are sent to the AI service you choose. Check that this is allowed for your evidence.</p>
          <p><a href="https://github.com/SAICHARAN-TEJ/CRIMESCOPE">Get the source code on GitHub</a></p>
        </div>
      </section>
    </main>

    <footer class="small soft">
      <span>CrimeScope is free software under the AGPL-3.0 licence.</span>
      <span>The case shown here is invented.</span>
    </footer>
  </div>
</template>

<style scoped>
.home { --side: clamp(1.25rem, 5vw, 4rem); overflow-x: clip; }
.top, main > section, footer { width: min(76rem, 100%); margin-inline: auto; padding-inline: var(--side); }
.top { display: flex; align-items: center; justify-content: space-between; padding-block: 1rem; }
.top nav { display: flex; align-items: center; gap: 1.5rem; }
.top nav a:not(.btn) { color: var(--ink); }
.brand { font: 600 1.1875rem/1.5 var(--font-display); letter-spacing: -0.016em; color: var(--ink); }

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

.steps, .limits, .yours { padding-block: clamp(3rem, 8vh, 5.5rem); }
section > h2 { font-size: clamp(1.75rem, 3.6vw, 2.75rem); line-height: 1.1; letter-spacing: -0.026em; }
.steps ol { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 2.5rem; margin-top: 2.5rem; }
.steps h3 { font-size: 1.3125rem; margin-bottom: 0.5rem; }
.steps p { color: var(--ink-2); }
.limits, .yours { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 1.5rem 3rem; }
.limits > div, .yours > div { display: grid; gap: 1.1rem; max-width: 38rem; font-size: 1.1875rem; line-height: 1.5; letter-spacing: -0.01em; }
.limits { padding-bottom: 0; }

footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.5rem 2rem; padding-block: 2rem 3rem; }

@media (max-width: 56rem) {
  .steps ol { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .proof { grid-template-columns: minmax(0, 1fr); }
  figure { padding: 0 1rem; }
  .paper { height: 19rem; }
  .limits, .yours { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 32rem) { .steps ol { grid-template-columns: minmax(0, 1fr); gap: 1.75rem; } .top nav { gap: 1rem; } }
</style>
