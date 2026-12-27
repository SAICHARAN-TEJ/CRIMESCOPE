<script setup lang="ts">
import { ref } from 'vue'
import { BRAND } from '@/brand'

const props = defineProps<{ codes: string[] }>()
defineEmits<{ done: [] }>()
const saved = ref(false)

function download() {
  const text = `${BRAND} recovery codes\nEach works once. Keep them where only you can find them.\n\n${props.codes.join('\n')}\n`
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
  link.download = 'recovery-codes.txt'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}
</script>

<template>
  <div class="stack">
    <h1 tabindex="-1">Keep your recovery codes</h1>
    <p>If you lose your phone or passkey, one of these opens your account together with your password. Each works once. They are not shown again.</p>
    <ul class="codes num"><li v-for="c in codes" :key="c">{{ c }}</li></ul>
    <button type="button" class="btn" @click="download">Download as a text file</button>
    <label class="check"><input v-model="saved" type="checkbox" /> I have stored them in a safe place</label>
    <button type="button" class="btn primary large" :disabled="!saved" @click="$emit('done')">Continue</button>
  </div>
</template>

<style scoped>
.codes { display: grid; gap: 0.35rem; width: 100%; padding: 1rem; border-radius: var(--r-m); background: var(--bg-soft); font-family: ui-monospace, "Cascadia Mono", Consolas, monospace; font-size: 0.9rem; overflow-x: auto; }
</style>
