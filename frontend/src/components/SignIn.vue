<script setup lang="ts">
/** Every way in: password and second step, passkey, sign-up, forgotten password, activation code. */
import { computed, nextTick, onMounted, ref } from 'vue'
import { auth, enter, type SignInRules, type Step } from '@/api'
import { BRAND } from '@/brand'
import { canUsePasskeys, signInWithPasskey } from '@/passkeys'
import { messageOf } from '@/store'
import AddSecondStep from './AddSecondStep.vue'
import RecoveryCodes from './RecoveryCodes.vue'

type Screen = 'password' | 'app' | 'recovery' | 'set_up' | 'codes' | 'email' | 'code' | 'name' | 'new_password' | 'activate'
const props = defineProps<{ again?: string; activation?: string }>()
const emit = defineEmits<{ done: [] }>()

const rules = ref<SignInRules>({ signup: false, mail: false, two_step_required: true, passkeys: false, min_password: 12 })
const screen = ref<Screen>(props.activation ? 'activate' : 'password')
const purpose = ref<'signup' | 'reset'>('signup')
const username = ref(props.again ?? '')
const password = ref('')
const email = ref('')
const code = ref('')
const ticket = ref(props.activation ?? '')
const request = ref('')
const ways = ref<Step['ways']>([])
const finished = ref<Step>()
const visible = ref(false)
const busy = ref(false)
const problem = ref('')
const root = ref<HTMLElement>()

onMounted(async () => { rules.value = await auth.rules().catch(() => rules.value) })
const passkeys = computed(() => rules.value.passkeys && canUsePasskeys())

const TITLES: Record<Screen, string> = {
  password: props.again ? 'Confirm it is you' : 'Sign in', app: 'Enter the code from your app', recovery: 'Use a recovery code',
  set_up: 'Add a second step', codes: '', email: '', code: 'Check your e-mail', name: 'Choose a name and password',
  new_password: 'Choose a new password', activate: 'Choose your password',
}
const title = computed(() => screen.value === 'email' ? (purpose.value === 'signup' ? 'Create an account' : 'Reset your password') : TITLES[screen.value])

function show(next: Screen) {
  screen.value = next
  problem.value = code.value = ''
  visible.value = false
  if (next !== 'app' && next !== 'recovery') password.value = ''
  void nextTick(() => (root.value?.querySelector<HTMLElement>('input') ?? root.value?.querySelector<HTMLElement>('h1'))?.focus())
}

async function run(work: () => Promise<void>) {
  busy.value = true
  problem.value = ''
  try {
    await work()
  } catch (e) {
    problem.value = messageOf(e)
    code.value = ''
  } finally {
    busy.value = false
  }
}

/** Goes to whatever the server says comes next. */
function follow(step: Step) {
  finished.value = step
  if (step.recovery_codes.length) return show('codes')
  if (step.next === 'done') return finish()
  ticket.value = step.ticket
  ways.value = step.ways
  show(step.next === 'set_up' ? 'set_up' : step.ways.includes('app') ? 'app' : 'recovery')
}
function finish() {
  enter(finished.value!)
  emit('done')
}

const passkey = () => run(async () => follow(await signInWithPasskey()))
const submit = () => run(async () => {
  switch (screen.value) {
    case 'password': return follow(await auth.password(username.value.trim(), password.value))
    case 'app': return follow(await auth.app(ticket.value, code.value))
    case 'recovery': return follow(await auth.recovery(ticket.value, code.value))
    case 'email':
      request.value = (await (purpose.value === 'signup' ? auth.signUp(email.value) : auth.forgot(email.value))).request
      return show('code')
    case 'code':
      ticket.value = (await (purpose.value === 'signup' ? auth.signUpCode : auth.resetCode)(request.value, code.value)).ticket
      return show(purpose.value === 'signup' ? 'name' : 'new_password')
    case 'name': return follow(await auth.finishSignUp(ticket.value, username.value.trim().toLowerCase(), password.value))
    case 'new_password': return follow(await auth.reset(ticket.value, password.value))
    case 'activate': return follow(await auth.activate(ticket.value, password.value))
  }
})
function start(what: 'signup' | 'reset') {
  purpose.value = what
  show('email')
}
const choosing = computed(() => ['name', 'new_password', 'activate'].includes(screen.value))
</script>

<template>
  <div ref="root" class="sign-in" :class="{ again }">
    <RecoveryCodes v-if="screen === 'codes'" class="box" :codes="finished!.recovery_codes" @done="finish" />

    <div v-else-if="screen === 'set_up'" class="box stack">
      <h1 tabindex="-1">{{ title }}</h1>
      <p>A password can be stolen. A second step keeps your cases closed even then.</p>
      <AddSecondStep :ticket="ticket" :passkeys="rules.passkeys" @done="follow" />
    </div>

    <form v-else class="box stack" @submit.prevent="submit">
      <router-link v-if="!again" to="/" class="brand">{{ BRAND }}</router-link>
      <h1 tabindex="-1">{{ title }}</h1>

      <template v-if="screen === 'password'">
        <button v-if="passkeys" type="button" class="btn large wide" :disabled="busy" @click="passkey">Use a passkey</button>
        <p v-if="passkeys" class="or small soft">or with your password</p>
        <label class="field"><span>Username or e-mail</span>
          <input v-model="username" class="input" name="username" autocomplete="username webauthn" autocapitalize="none" spellcheck="false" :readonly="!!again" required /></label>
      </template>
      <p v-else-if="screen === 'email'">{{ purpose === 'signup' ? 'We send you a code to check that the address is yours.' : 'We send you a code. You still need your second step to sign in.' }}</p>
      <p v-else-if="screen === 'code'">If the address <strong>{{ email }}</strong> can be used, a six-digit code is on its way. It works for 10 minutes. Look in the spam folder too.</p>
      <p v-else-if="screen === 'app'">Open your authenticator app and type the six digits.</p>
      <p v-else-if="screen === 'recovery'">One of the codes you stored when you set up your account.</p>
      <p v-else-if="screen === 'activate'">Your administrator made this account for you.</p>

      <label v-if="screen === 'email'" class="field"><span>E-mail</span>
        <input v-model="email" class="input" type="email" name="email" autocomplete="email" required /></label>
      <label v-if="screen === 'code' || screen === 'app'" class="field"><span>Six-digit code</span>
        <input v-model="code" class="input num code" name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required /></label>
      <label v-if="screen === 'recovery'" class="field"><span>Recovery code</span>
        <input v-model="code" class="input" name="recovery" autocomplete="off" autocapitalize="characters" spellcheck="false" minlength="24" required /></label>
      <label v-if="screen === 'name'" class="field"><span>Username</span>
        <input v-model="username" class="input" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" pattern="[A-Za-z0-9][A-Za-z0-9_.\-]{2,31}" required />
        <small class="soft">Colleagues see this name. 3 to 32 letters or digits</small></label>
      <div v-if="screen === 'password' || choosing" class="field">
        <label for="password">{{ choosing ? 'New password' : 'Password' }}</label>
        <span class="secret">
          <input id="password" v-model="password" class="input" name="password" :type="visible ? 'text' : 'password'" required
            :autocomplete="choosing ? 'new-password' : 'current-password'" :minlength="choosing ? rules.min_password : undefined" maxlength="128" />
          <button type="button" class="btn plain" :aria-pressed="visible" @click="visible = !visible">{{ visible ? 'Hide' : 'Show' }}</button>
        </span>
        <small v-if="choosing" class="soft">At least {{ rules.min_password }} characters. A few unrelated words work well</small>
      </div>

      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
      <button class="btn primary large wide" :disabled="busy">{{ busy ? 'One moment' : screen === 'email' ? 'Send the code' : screen === 'password' && !again ? 'Sign in' : 'Continue' }}</button>

      <div class="more">
        <button v-if="screen === 'app' && ways.includes('passkey') && passkeys" type="button" class="btn plain" @click="passkey">Use a passkey instead</button>
        <button v-if="screen === 'app' && ways.includes('recovery')" type="button" class="btn plain" @click="show('recovery')">I do not have my phone</button>
        <button v-if="screen === 'recovery' && ways.includes('app')" type="button" class="btn plain" @click="show('app')">Use the app instead</button>
        <template v-if="screen === 'password' && !again">
          <button v-if="rules.mail" type="button" class="btn plain" @click="start('reset')">Forgot password</button>
          <button v-if="rules.signup" type="button" class="btn plain" @click="start('signup')">Create an account</button>
          <router-link to="/demo" class="btn plain">Look at the demo</router-link>
        </template>
        <button v-if="screen === 'code'" type="button" class="btn plain" @click="show('email')">Send another code</button>
        <button v-if="!['password', 'activate'].includes(screen)" type="button" class="btn plain" @click="show('password')">Back to sign-in</button>
      </div>
      <p v-if="screen === 'recovery' && !rules.mail" class="small soft">Lost everything? An administrator can reset your sign-in.</p>
    </form>
  </div>
</template>

<style scoped>
.sign-in { min-height: 100dvh; display: grid; place-items: center; padding: 2rem 1.25rem; background: var(--bg-soft); }
.box { width: min(25rem, 100%); padding: clamp(1.5rem, 5vw, 2.25rem); border-radius: var(--r-l); background: var(--bg-raised); box-shadow: var(--shadow); gap: 1.1rem; }
.again { min-height: 0; padding: 0; background: none; }
.again .box { width: 100%; padding: 0; box-shadow: none; }
.brand { font: 600 1.0625rem/1.4 var(--font-display); color: var(--ink); }
h1 { font-size: 1.625rem; }
.wide { width: 100%; }
.or { justify-self: center; }
.code { font-size: 1.5rem; letter-spacing: 0.3em; }
.secret { position: relative; display: block; }
.secret .input { padding-right: 4.5rem; }
.secret .btn { position: absolute; inset: 0.15rem 0.35rem 0.15rem auto; min-height: 0; }
.more { display: flex; flex-wrap: wrap; gap: 0.25rem 0.5rem; margin-left: -0.5rem; }
</style>
