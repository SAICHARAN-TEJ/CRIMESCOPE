<script setup lang="ts">
import { ref } from 'vue'
import { account, auth } from '@/api'
import { messageOf } from '@/store'

const dialog = ref<HTMLDialogElement>()
const panel = ref<'' | 'password'>('')
const first = ref('')
const second = ref('')
const busy = ref(false)
const problem = ref('')
const done = ref('')

function show(next: typeof panel.value) {
  panel.value = next
  first.value = second.value = problem.value = done.value = ''
}

defineExpose({ open: () => { show(''); dialog.value?.showModal() } })

async function run(work: () => Promise<unknown>, message: string) {
  busy.value = true
  problem.value = ''
  try {
    await work()
    show('')
    done.value = message
  } catch (e) {
    problem.value = messageOf(e)
  } finally {
    busy.value = false
  }
}

const save = () => run(() => auth.changePassword(first.value, second.value), 'Password changed. Other devices are signed out.')
</script>

<template>
  <dialog ref="dialog" aria-labelledby="account-title">
    <div class="stack">
      <h2 id="account-title">{{ panel ? 'Change password' : account?.username }}</h2>
      <p v-if="done" class="note" role="status">{{ done }}</p>
      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>

      <template v-if="!panel">
        <button class="btn" @click="show('password')">Change password</button>
        <router-link v-if="account?.isAdmin" to="/team" class="btn" @click="dialog?.close()">People and plan</router-link>
        <button class="btn danger" :disabled="busy" @click="run(auth.signOut, '')">Sign out</button>
        <button class="btn plain" @click="dialog?.close()">Close</button>
      </template>

      <form v-else class="stack form" @submit.prevent="save">
        <label class="field">
          <span>Current password</span>
          <input v-model="first" class="input" type="password" autocomplete="current-password" required />
        </label>
        <label class="field">
          <span>New password</span>
          <input v-model="second" class="input" type="password" autocomplete="new-password" minlength="10" required />
          <small class="soft">At least 10 characters</small>
        </label>
        <div class="actions">
          <button class="btn primary" :disabled="busy">Change password</button>
          <button type="button" class="btn" @click="show('')">Cancel</button>
        </div>
      </form>
    </div>
  </dialog>
</template>

<style scoped>
.form { width: 100%; }
.actions { display: flex; gap: 0.6rem; }
</style>
