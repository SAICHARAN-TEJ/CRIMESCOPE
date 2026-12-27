<script setup lang="ts">
/** Sets up a passkey or an authenticator app, during the first sign-in or later. */
import { ref } from 'vue'
import { me, type Step } from '@/api'
import { addPasskey, canUsePasskeys } from '@/passkeys'
import { messageOf } from '@/store'

const props = defineProps<{ ticket?: string; passkeys: boolean; only?: 'app' | 'passkey' }>()
const emit = defineEmits<{ done: [step: Step] }>()
const app = ref<{ setup: string; secret: string; picture: string }>()
const code = ref('')
const busy = ref(false)
const problem = ref('')
const showPasskey = props.passkeys && canUsePasskeys() && props.only !== 'app'

async function run(work: () => Promise<void>) {
  busy.value = true
  problem.value = ''
  try { await work() } catch (e) { problem.value = messageOf(e); code.value = '' } finally { busy.value = false }
}
const passkey = () => run(async () => emit('done', await addPasskey(props.ticket)))
const start = () => run(async () => { app.value = await me.startApp(props.ticket) })
const confirm = () => run(async () => emit('done', await me.confirmApp(app.value!.setup, code.value, props.ticket)))
</script>

<template>
  <div class="stack">
    <template v-if="!app">
      <button v-if="showPasskey" type="button" class="way" :disabled="busy" @click="passkey">
        <strong>Passkey</strong><span>Your fingerprint, face or device PIN. The safest and quickest way.</span>
      </button>
      <button v-if="only !== 'passkey'" type="button" class="way" :disabled="busy" @click="start">
        <strong>Authenticator app</strong><span>A six-digit code from an app on your phone, next to your password.</span>
      </button>
    </template>
    <form v-else class="stack" @submit.prevent="confirm">
      <p>Scan this picture with your authenticator app, then type the code it shows.</p>
      <img :src="app.picture" alt="QR code for your authenticator app" width="200" height="200" />
      <details><summary>I cannot scan it</summary><p class="secret">{{ app.secret.match(/.{1,4}/g)?.join(' ') }}</p></details>
      <label class="field"><span>Six-digit code</span>
        <input v-model="code" class="input num" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required autofocus /></label>
      <button class="btn primary large" :disabled="busy || code.length !== 6">Confirm</button>
    </form>
    <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
  </div>
</template>

<style scoped>
.stack { width: 100%; }
.way { display: grid; gap: 0.2rem; width: 100%; padding: 1rem 1.15rem; border: 1px solid var(--line); border-radius: var(--r-m); background: var(--bg-raised); text-align: left; }
.way:hover:not(:disabled) { border-color: var(--blue); }
.way span { color: var(--ink-2); font-size: 0.9375rem; }
img { border-radius: var(--r-s); background: #fff; }
.secret { margin-top: 0.4rem; font-family: ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }
summary { cursor: pointer; color: var(--blue); }
</style>
