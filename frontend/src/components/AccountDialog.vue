<script setup lang="ts">
import { ref } from 'vue'
import { account, auth } from '@/api'
import { messageOf } from '@/store'

const dialog = ref<HTMLDialogElement>()
const panel = ref<'' | 'password' | 'person'>('')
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

const save = () =>
  panel.value === 'password'
    ? run(() => auth.changePassword(first.value, second.value), 'Password changed. Other devices are signed out.')
    : run(() => auth.addPerson(first.value.trim().toLowerCase(), second.value), 'Account created. Pass on the username and password safely.')
</script>

<template>
  <dialog ref="dialog" aria-labelledby="account-title">
    <div class="stack">
      <h2 id="account-title">{{ panel === 'password' ? 'Change password' : panel === 'person' ? 'Add a person' : account?.username }}</h2>
      <p v-if="done" class="note" role="status">{{ done }}</p>
      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>

      <template v-if="!panel">
        <button class="btn" @click="show('password')">Change password</button>
        <button v-if="account?.isAdmin" class="btn" @click="show('person')">Add a person</button>
        <button class="btn danger" :disabled="busy" @click="run(auth.signOut, '')">Sign out</button>
        <button class="btn plain" @click="dialog?.close()">Close</button>
      </template>

      <form v-else class="stack form" @submit.prevent="save">
        <label class="field">
          <span>{{ panel === 'password' ? 'Current password' : 'Username' }}</span>
          <input v-if="panel === 'password'" v-model="first" class="input" type="password" autocomplete="current-password" required />
          <input v-else v-model="first" class="input" autocomplete="off" autocapitalize="none" spellcheck="false" required />
        </label>
        <label class="field">
          <span>{{ panel === 'password' ? 'New password' : 'First password' }}</span>
          <input v-model="second" class="input" type="password" autocomplete="new-password" minlength="10" required />
          <small class="soft">At least 10 characters</small>
        </label>
        <div class="actions">
          <button class="btn primary" :disabled="busy">{{ panel === 'password' ? 'Change password' : 'Add person' }}</button>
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
