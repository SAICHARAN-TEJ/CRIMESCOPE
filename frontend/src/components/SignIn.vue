<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { auth } from '@/api'
import { BRAND } from '@/brand'
import { messageOf } from '@/store'

const username = ref('')
const password = ref('')
const signup = ref(false)
const creating = ref(false)
const busy = ref(false)
const problem = ref('')

onMounted(async () => {
  signup.value = await auth.config().then((c) => c.signup, () => false)
})

async function submit() {
  busy.value = true
  problem.value = ''
  try {
    const name = username.value.trim().toLowerCase()
    await (creating.value ? auth.signUp(name, password.value) : auth.signIn(username.value.trim(), password.value))
  } catch (e) {
    problem.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="sign-in">
    <form @submit.prevent="submit">
      <router-link to="/" class="brand">{{ BRAND }}</router-link>
      <h1>{{ creating ? 'Create your account' : 'Sign in' }}</h1>
      <label class="field">
        <span>Username</span>
        <input v-model="username" class="input" name="username" autocomplete="username" autocapitalize="none"
          spellcheck="false" required autofocus />
      </label>
      <label class="field">
        <span>Password</span>
        <input v-model="password" class="input" name="password" type="password" required
          :autocomplete="creating ? 'new-password' : 'current-password'" :minlength="creating ? 10 : undefined" />
        <small v-if="creating" class="soft">At least 10 characters</small>
      </label>
      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
      <button class="btn primary large" :disabled="busy">
        {{ busy ? 'One moment' : creating ? 'Create account' : 'Sign in' }}
      </button>
      <button v-if="signup" type="button" class="btn plain" @click="creating = !creating; problem = ''">
        {{ creating ? 'I already have an account' : 'Create an account' }}
      </button>
      <router-link to="/demo" class="small">Look at the demo case instead</router-link>
    </form>
  </main>
</template>

<style scoped>
.sign-in { min-height: 100dvh; display: grid; place-items: center; padding: 2rem 1.25rem; background: var(--bg-soft); }
form { width: min(22rem, 100%); display: grid; gap: 1.1rem; }
.brand { font-weight: 600; color: var(--ink); }
h1 { margin-bottom: 0.4rem; }
form > a.small { justify-self: center; }
.brand { justify-self: start; }
</style>
