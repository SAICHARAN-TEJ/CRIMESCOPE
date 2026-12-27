<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { account, team } from '@/api'
import { messageOf } from '@/store'
import type { Activity, Team } from '@/types'

const PLANS = { community: 'Community', team: 'Team', enterprise: 'Enterprise' }
const ACTIONS: Record<string, string> = {
  signed_in: 'signed in', sign_in_failed: 'failed to sign in', account_created: 'created an account',
  password_changed: 'changed the password', signed_out: 'signed out', device_signed_out: 'signed out a device',
  session_stolen: 'had a copied session, which was ended', second_step_added: 'added a way to sign in', second_step_removed: 'removed a way to sign in',
  recovery_codes_made: 'made new recovery codes', email_changed: 'changed the e-mail address', sign_in_reset: 'reset the sign-in of', person_added: 'added a person', person_removed: 'removed a person',
  case_started: 'started a case', case_opened: 'opened a case', case_run_again: 'ran a case again', case_deleted: 'deleted a case',
  case_shared: 'shared a case', case_unshared: 'stopped sharing a case', evidence_read: 'read the evidence',
  question_asked: 'asked a question', what_if_asked: 'asked a what-if', report_exported: 'exported a report',
  activity_exported: 'exported the activity log',
}
const info = ref<Team>()
const rows = ref<Activity[]>([])
const more = ref(false)
const problem = ref('')
const done = ref('')
const busy = ref(false)
const adding = ref(false)
const form = ref({ username: '', admin: false })
const handover = ref<{ name: string; link: string }>()
const leaving = ref('')
const confirmDialog = ref<HTMLDialogElement>()

const full = computed(() => !!info.value && info.value.people.length >= info.value.seats)
const day = (d: string) => new Date(d).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })
const time = (d: string) => new Date(d).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** Shows the message, or the text that the work returns. */
async function run(work: () => Promise<unknown>, message = '') {
  busy.value = true
  problem.value = done.value = ''
  try {
    const text = await work()
    done.value = typeof text === 'string' ? text : message
  } catch (e) {
    problem.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
async function load() {
  info.value = await team.get()
  if (info.value.features.includes('activity')) {
    rows.value = await team.activity()
    more.value = rows.value.length === 100
  }
}
onMounted(() => run(load))

const older = () => run(async () => {
  const next = await team.activity(rows.value[rows.value.length - 1].id)
  rows.value.push(...next)
  more.value = next.length === 100
})
const add = () => run(async () => {
  const name = form.value.username.trim().toLowerCase()
  hand(name, (await team.add(name, form.value.admin)).code)
  adding.value = false
  form.value = { username: '', admin: false }
  await load()
})
const hand = (name: string, code: string) => { handover.value = { name, link: `${location.origin}/activate#${code}` } }
const reset = (name: string) => run(async () => { hand(name, (await team.reset(name)).code); await load() })
const copy = () => run(() => navigator.clipboard.writeText(handover.value!.link), 'Copied.')
function ask(username: string) {
  leaving.value = username
  confirmDialog.value?.showModal()
}
const remove = () => {
  confirmDialog.value?.close()
  return run(async () => { await team.remove(leaving.value); await load() }, `${leaving.value} was removed. Their cases are now yours.`)
}
const check = () => run(async () => {
  const r = await team.check()
  if (!r.intact) throw new Error(`The log was changed. The first wrong line is from ${time(r.broken_at!)}.`)
  return `The log is unchanged. Lines checked: ${r.rows}`
})
</script>

<template>
  <div class="team">
    <h1>People and plan</h1>
    <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
    <p v-if="done" class="note" role="status">{{ done }}</p>

    <template v-if="info">
      <section>
        <h2>{{ PLANS[info.plan] }} plan</h2>
        <p v-if="info.problem" class="note bad">{{ info.problem }}</p>
        <p v-else-if="info.state === 'grace'" class="note warn">The licence ended on {{ day(info.expires!) }}. Paid features keep working for 30 days after that date.</p>
        <p v-else-if="info.state === 'ended'" class="note warn">The licence ended on {{ day(info.expires!) }}. Everyone can still sign in, and no case was deleted.</p>
        <p v-else-if="info.expires" class="soft">Licensed to {{ info.customer }} until {{ day(info.expires) }}.</p>
        <p class="soft">{{ info.people.length }} of {{ info.seats }} people. To change the plan, put the new key in LICENCE_KEY on the server and restart.</p>
      </section>

      <section>
        <header><h2>People</h2><button v-if="!adding" class="btn" :disabled="full" @click="adding = true">Add a person</button></header>
        <p v-if="full" class="soft small">Your plan is full.</p>
        <form v-if="adding" class="stack add" @submit.prevent="add">
          <label class="field"><span>Username</span><input v-model="form.username" class="input" autocomplete="off" autocapitalize="none" spellcheck="false" required /></label>
          <label class="check"><input v-model="form.admin" type="checkbox" /> Administrator</label>
          <div class="actions"><button class="btn primary" :disabled="busy">Add person</button><button type="button" class="btn" @click="adding = false">Cancel</button></div>
        </form>
        <div v-if="handover" class="note handover">
          <p><strong>Give this link to {{ handover.name }}.</strong> It works once, for 24 hours. With it they choose a password and a second step. You will not learn either.</p>
          <p class="link">{{ handover.link }}</p>
          <div class="actions"><button type="button" class="btn" @click="copy">Copy the link</button><button type="button" class="btn plain" @click="handover = undefined">Done</button></div>
        </div>
        <ul class="rows people">
          <li v-for="p in info.people" :key="p.username">
            <span><strong>{{ p.username }}</strong><span class="small soft">{{ p.is_admin ? 'Administrator, ' : '' }}{{ p.cases }} {{ p.cases === 1 ? 'case' : 'cases' }}{{ p.two_step ? '' : ', has not set up sign-in yet' }}</span></span>
            <span v-if="p.username !== account?.username" class="actions">
              <button class="btn" :disabled="busy" :aria-label="`Reset the sign-in of ${p.username}`" @click="reset(p.username)">Reset sign-in</button>
              <button class="btn danger" :disabled="busy" :aria-label="`Remove ${p.username}`" @click="ask(p.username)">Remove</button>
            </span>
          </li>
        </ul>
      </section>

      <section>
        <header>
          <h2>Activity</h2>
          <div v-if="info.features.includes('activity')" class="actions">
            <button class="btn" :disabled="busy" @click="check">Check for changes</button>
            <button class="btn" :disabled="busy" @click="run(team.export)">Download</button>
          </div>
        </header>
        <p v-if="!info.features.includes('activity')" class="soft">A record of who opened, shared, exported or deleted what, which shows when a line was changed later. Part of the Enterprise plan.</p>
        <template v-else>
          <ul class="rows log">
            <li v-for="r in rows" :key="r.id">
              <time class="small soft num" :datetime="r.at">{{ time(r.at) }}</time>
              <span><strong>{{ r.actor }}</strong> {{ ACTIONS[r.action] ?? r.action }} <span class="soft small">{{ [r.target.slice(0, 32), r.detail].filter(Boolean).join(', ') }}</span></span>
            </li>
          </ul>
          <button v-if="more" class="btn" :disabled="busy" @click="older">Show older</button>
        </template>
      </section>
    </template>

    <dialog ref="confirmDialog" aria-labelledby="remove-title">
      <div class="stack">
        <h2 id="remove-title">Remove {{ leaving }}?</h2>
        <p>They are signed out at once. Their cases are kept and become yours.</p>
        <div class="actions"><button class="btn danger" @click="remove">Remove person</button><button class="btn" @click="confirmDialog?.close()">Keep</button></div>
      </div>
    </dialog>
  </div>
</template>

<style scoped>
.team { display: grid; gap: 2.5rem; width: 100%; }
section { display: grid; gap: 0.75rem; }
section header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; }
.actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.add { max-width: 24rem; }

.people li { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding: 0.75rem 0; }
.people li > span:first-child { display: grid; }
.handover { display: grid; gap: 0.6rem; }
.link { font-family: ui-monospace, Consolas, monospace; font-size: 0.875rem; overflow-wrap: anywhere; user-select: all; }
.log li { display: grid; grid-template-columns: 11rem minmax(0, 1fr); gap: 1rem; padding: 0.6rem 0; overflow-wrap: anywhere; }
@media (max-width: 40rem) { .log li { grid-template-columns: minmax(0, 1fr); gap: 0; } }
</style>
