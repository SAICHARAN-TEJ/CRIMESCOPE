<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { account, auth, me, type SignInRules, type Step } from '@/api'
import { addPasskey, canUsePasskeys, deviceName } from '@/passkeys'
import { messageOf } from '@/store'
import type { Account } from '@/types'
import AddSecondStep from './AddSecondStep.vue'
import RecoveryCodes from './RecoveryCodes.vue'

const info = ref<Account>()
const rules = ref<SignInRules>()
const panel = ref<'' | 'password' | 'email' | 'code' | 'app' | 'codes'>('')
const codes = ref<string[]>([])
const form = ref({ current: '', next: '', email: '', code: '' })
const request = ref('')
const busy = ref(false)
const problem = ref('')
const done = ref('')

const time = (s: number) => new Date(s * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const day = (d: string) => new Date(d).toLocaleDateString(undefined, { dateStyle: 'medium' })
const passkeys = computed(() => rules.value?.passkeys && canUsePasskeys())

const load = async () => { info.value = await me.get() }
onMounted(() => run(async () => { [, rules.value] = await Promise.all([load(), auth.rules()]) }))

async function run(work: () => Promise<unknown>, message = '') {
  busy.value = true
  problem.value = done.value = ''
  try {
    await work()
    done.value = message
  } catch (e) {
    problem.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
function open(what: typeof panel.value) {
  panel.value = what
  form.value = { current: '', next: '', email: '', code: '' }
  problem.value = done.value = ''
}
const change = (work: () => Promise<unknown>, message: string) => run(async () => { await work(); panel.value = ''; await load() }, message)
const savePassword = () => change(() => auth.changePassword(form.value.current, form.value.next), 'Your password is new. Every other device is signed out.')
const sendCode = () => run(async () => { request.value = (await me.email(form.value.email)).request; panel.value = 'code' })
const saveEmail = () => change(() => me.emailCode(request.value, form.value.code), 'Your e-mail address is new.')

function added(step: Step) {
  if (step.recovery_codes.length) { codes.value = step.recovery_codes; panel.value = 'codes' } else panel.value = ''
  void run(load, 'A new way to sign in was added.')
}
const newPasskey = () => run(async () => added(await addPasskey()))
const newCodes = () => run(async () => { codes.value = await me.newCodes(); panel.value = 'codes' })
</script>

<template>
  <div class="account">
    <RecoveryCodes v-if="panel === 'codes'" :codes="codes" @done="panel = ''; run(load)" />
    <template v-else>
      <header class="line"><h1>{{ account?.username }}</h1><button class="btn" :disabled="busy" @click="run(auth.signOut)">Sign out</button></header>
      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
      <p v-if="done" class="note" role="status">{{ done }}</p>
      <p v-if="account?.isAdmin"><router-link to="/team">People, plan and activity</router-link></p>

      <template v-if="info">
        <section>
          <h2>How you sign in</h2>
          <ul class="rows">
            <li v-for="k in info.passkeys" :key="k.id" class="line">
              <span><strong>Passkey: {{ k.name }}</strong><span class="small soft">Added {{ day(k.created) }}</span></span>
              <button class="btn" :disabled="busy" :aria-label="`Remove passkey ${k.name}`" @click="change(() => me.removePasskey(k.id), 'The passkey was removed. Every other device is signed out.')">Remove</button>
            </li>
            <li class="line">
              <span><strong>Authenticator app</strong><span class="small soft">{{ info.app ? 'On' : 'Not set up' }}</span></span>
              <button v-if="info.app" class="btn" :disabled="busy" @click="change(me.removeApp, 'The app was removed. Every other device is signed out.')">Remove</button>
              <button v-else class="btn" @click="open('app')">Set up</button>
            </li>
            <li class="line">
              <span><strong>Password</strong><span class="small soft">Needs a second step</span></span>
              <button class="btn" @click="open('password')">Change</button>
            </li>
            <li class="line">
              <span><strong>Recovery codes</strong><span class="small" :class="info.codes_left > 2 ? 'soft' : 'few'">{{ info.codes_left }} left</span></span>
              <button class="btn" :disabled="busy" @click="newCodes">Make new ones</button>
            </li>
            <li v-if="rules?.mail" class="line">
              <span><strong>E-mail</strong><span class="small soft">{{ info.email ?? 'None. You need one to reset a forgotten password' }}</span></span>
              <button class="btn" @click="open('email')">{{ info.email ? 'Change' : 'Add' }}</button>
            </li>
          </ul>
          <button v-if="passkeys" class="btn primary" :disabled="busy" @click="newPasskey">Add a passkey</button>
        </section>

        <AddSecondStep v-if="panel === 'app'" :passkeys="false" only="app" class="panel" @done="added" />
        <form v-if="panel === 'password'" class="stack panel" @submit.prevent="savePassword">
          <label class="field"><span>Current password</span><input v-model="form.current" class="input" type="password" autocomplete="current-password" required autofocus /></label>
          <label class="field"><span>New password</span><input v-model="form.next" class="input" type="password" autocomplete="new-password" :minlength="rules?.min_password" maxlength="128" required /><small class="soft">At least {{ rules?.min_password }} characters</small></label>
          <button class="btn primary" :disabled="busy">Change password</button>
        </form>
        <form v-if="panel === 'email'" class="stack panel" @submit.prevent="sendCode">
          <label class="field"><span>New e-mail address</span><input v-model="form.email" class="input" type="email" autocomplete="email" required autofocus /></label>
          <button class="btn primary" :disabled="busy">Send a code</button>
        </form>
        <form v-if="panel === 'code'" class="stack panel" @submit.prevent="saveEmail">
          <label class="field"><span>Six-digit code from the e-mail</span><input v-model="form.code" class="input num" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required autofocus /></label>
          <button class="btn primary" :disabled="busy">Confirm</button>
        </form>

        <section>
          <div class="line"><h2>Where you are signed in</h2>
            <button v-if="info.sessions.length > 1" class="btn" :disabled="busy" @click="change(me.endOthers, 'Every other device is signed out.')">Sign out the others</button></div>
          <ul class="rows">
            <li v-for="s in info.sessions" :key="s.id" class="line">
              <span><strong>{{ deviceName(s.device) }}</strong><span class="small soft">{{ s.here ? 'This device' : time(s.seen) }}, from {{ s.ip }}</span></span>
              <button v-if="!s.here" class="btn" :disabled="busy" @click="change(() => me.endSession(s.id), 'The device is signed out.')">Sign out</button>
            </li>
          </ul>
          <p class="small soft">A sign-in ends after 24 hours, or after an hour without use.</p>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.account { display: grid; gap: 1.75rem; width: min(44rem, 100%); }
section { display: grid; gap: 0.75rem; justify-items: start; }
.line { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; width: 100%; }
.rows > li { padding: 0.8rem 0; }
li > span { display: grid; min-width: 0; overflow-wrap: anywhere; }
.few { color: var(--red); }
.panel { max-width: 24rem; padding: 1.25rem; border: 1px solid var(--line); border-radius: var(--r-m); }
</style>
