<script setup lang="ts">
import { computed, ref } from 'vue'
import { BRAND, contactLink, PAYPAL_LINK } from '@/brand'
import { COMPARE, FAQ, PLANS, PRICE_PER_PERSON, TEAM_MIN } from './plans'

const people = ref(5)
const count = computed(() => Math.max(TEAM_MIN, Math.min(500, Math.round(Number(people.value) || TEAM_MIN))))
const yearly = computed(() => (count.value * PRICE_PER_PERSON * 12).toLocaleString('en-US'))
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>The analysis is the same in every plan</h1>
      <p>You pay for working together, for proof of who did what, and for help. Never for accuracy, security or your own data.</p>
    </section>

    <section class="plans" aria-label="Plans">
      <div v-for="p in PLANS" :key="p.id" class="plan">
        <h2>{{ p.name }}</h2>
        <p class="price">{{ p.price }}</p>
        <p class="soft">{{ p.priceNote }}</p>
        <p>{{ p.text }}</p>
        <router-link v-if="p.id === 'community'" to="/install" class="btn">Install it</router-link>
        <a v-else-if="p.id === 'team' && PAYPAL_LINK" class="btn primary" :href="PAYPAL_LINK">Pay with PayPal</a>
        <a v-else class="btn" :class="{ primary: p.id === 'team' }" :href="contactLink(`${BRAND} ${p.name} licence`)">{{ p.id === 'team' ? 'Ask for a licence' : 'Talk to us' }}</a>
      </div>
    </section>

    <section class="sum">
      <label for="people">Team for</label>
      <input id="people" v-model="people" class="input num" type="number" :min="TEAM_MIN" max="500" inputmode="numeric" />
      <output for="people">people is <strong class="num">${{ yearly }}</strong> a year</output>
      <p v-if="PAYPAL_LINK" class="small soft">On PayPal, enter {{ count }} as the quantity. You can pay with a card. We make your licence by hand and send it to the e-mail address you use there.</p>
    </section>

    <section class="compare">
      <h2 class="head">What each plan includes</h2>
      <div class="scroll" tabindex="0" role="region" aria-label="Plan comparison">
        <table>
          <thead><tr><td /><th v-for="p in PLANS" :key="p.id" scope="col">{{ p.name }}</th></tr></thead>
          <tbody>
            <tr v-for="[label, ...cells] in COMPARE" :key="label">
              <th scope="row">{{ label }}</th>
              <td v-for="(c, i) in cells" :key="i" :class="{ no: c === false }">{{ c === true ? 'Yes' : c === false ? 'No' : c }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="split">
      <h2>Questions</h2>
      <div>
        <details v-for="[q, a] in FAQ" :key="q"><summary>{{ q }}</summary><p>{{ a }}</p></details>
      </div>
    </section>
  </div>
</template>

<style scoped>
.plans { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-block: 1px solid var(--line); }
.plan { display: grid; gap: 0.6rem; align-content: start; grid-row: span 5; grid-template-rows: subgrid; padding: 2rem clamp(1rem, 2.5vw, 2.25rem); border-left: 1px solid var(--line); }
.plan:first-child { padding-left: 0; border-left: 0; }
.price { font: 560 2.25rem/1.15 var(--font-head); }
.plan .btn { width: fit-content; margin-top: 0.75rem; }
.sum { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; padding-block: 2rem; font-size: 1.3125rem; }
.sum .input { width: 6rem; font-size: 1.3125rem; }
.sum p { flex-basis: 100%; max-width: 41rem; }
.compare { padding-block: clamp(2rem, 6vh, 4rem); border-top: 1px solid var(--line); }
.scroll { margin-top: 1.75rem; overflow-x: auto; }
table { width: 100%; min-width: 40rem; border-collapse: collapse; }
th, td { padding: 0.85rem 1rem 0.85rem 0; border-top: 1px solid var(--line); text-align: left; vertical-align: top; }
thead th, thead td { border-top: 0; }
tbody th { width: 40%; font-weight: 400; }
.no { color: var(--ink-2); }
details { padding-block: 1rem; border-top: 1px solid var(--line); }
details:first-child { border-top: 0; padding-top: 0.25rem; }
summary { cursor: pointer; font-weight: 600; }
details p { margin-top: 0.6rem; }
@media (max-width: 44rem) {
  table { min-width: 0; font-size: 0.8125rem; line-height: 1.4; }
  th, td { padding-right: 0.6rem; }
  tbody th { width: 34%; }
}
@media (max-width: 50rem) {
  .plans { grid-template-columns: minmax(0, 1fr); }
  .plan, .plan:first-child { grid-row: auto; grid-template-rows: none; padding: 1.75rem 0; border-left: 0; border-top: 1px solid var(--line); }
  .plan:first-child { border-top: 0; }
}
</style>
