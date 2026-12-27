<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { messageOf, useCases } from '@/store'
import type { WhatIf } from '@/types'

const cases = useCases()
const hypothesis = ref('')
const busy = ref(false)
const problem = ref('')
const answers = ref<WhatIf[]>([])
let alive = true
onBeforeUnmount(() => (alive = false))

const VERDICT: Record<string, string> = {
  supports: 'The evidence supports this',
  contradicts: 'The evidence contradicts this',
  neutral: 'The evidence does not settle this',
  mixed: 'The experts disagree',
}
const EXPERT: Record<string, string> = { supports: 'Supports', contradicts: 'Contradicts', neutral: 'Not settled' }

async function ask() {
  busy.value = true
  problem.value = ''
  try {
    const source = cases.api()
    const id = await source.whatIf(cases.current!.job_id, hypothesis.value.trim())
    for (let tries = 0; alive && tries < 150; tries++) {
      const answer = await source.whatIfResult(id)
      if (answer.status === 'completed') {
        answers.value.unshift(answer)
        hypothesis.value = ''
        return
      }
      if (answer.status === 'failed') throw new Error(answer.result?.error)
      await new Promise((r) => setTimeout(r, 2000))
    }
    if (alive) throw new Error('This is taking too long. Try again later.')
  } catch (e) {
    problem.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

const changes = (r: NonNullable<WhatIf['result']>) => [
  ...(r.new_entities ?? []).map((e) => `New: ${e.name}`),
  ...(r.new_edges ?? []).map((e) => `New link: ${e.source} and ${e.target}`),
  ...(r.removed_entities ?? []).map((e) => `No longer fits: ${e.name}. ${e.reason ?? ''}`),
  ...(r.removed_edges ?? []).map((e) => `Link no longer fits: ${e.source} and ${e.target}. ${e.reason ?? ''}`),
]
</script>

<template>
  <div class="what-if">
    <form class="stack" @submit.prevent="ask">
      <label class="field">
        <span>What if</span>
        <textarea v-model="hypothesis" class="input" rows="2" maxlength="2000" required :disabled="busy" placeholder="someone else was driving the van?" />
      </label>
      <button class="btn primary" :disabled="busy || !hypothesis.trim()">{{ busy ? 'Testing against the evidence' : 'Test this idea' }}</button>
      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
    </form>
    <ul class="rows" aria-live="polite">
      <li v-for="(a, i) in answers" :key="answers.length - i">
        <p class="soft">{{ a.hypothesis }}</p>
        <h2>{{ VERDICT[a.result?.consensus_verdict ?? 'neutral'] }}</h2>
        <dl>
          <template v-for="e in a.result?.evaluations" :key="e.persona_name">
            <dt>{{ e.persona_role || e.persona_name }}<span class="small soft">{{ EXPERT[e.verdict] }}</span></dt>
            <dd class="prose">{{ e.reasoning }}</dd>
          </template>
        </dl>
        <template v-if="a.result && changes(a.result).length">
          <h3>What would change</h3>
          <ul><li v-for="c in changes(a.result)" :key="c">{{ c }}</li></ul>
        </template>
        <p v-for="w in a.result?.warnings" :key="w" class="small soft">{{ w }}</p>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.what-if { display: grid; gap: 2.5rem; }
form { max-width: 40rem; }
.rows > li { display: grid; gap: 0.6rem; }
dl { display: grid; gap: 0.3rem; margin-top: 0.5rem; }
dt { display: flex; gap: 0.7rem; align-items: baseline; font-weight: 600; }
dt span { font-weight: 400; }
dd { margin: 0 0 0.8rem; }
</style>
