<script setup lang="ts">
import { ref } from 'vue'
import { messageOf, useCases } from '@/store'

const cases = useCases()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const busy = ref(false)
const problem = ref('')

defineExpose({ open: () => { name.value = problem.value = ''; dialog.value?.showModal() } })

async function run(work: () => Promise<void>) {
  busy.value = true
  problem.value = ''
  try {
    await work()
  } catch (e) {
    problem.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
const add = () => run(async () => { await cases.share(name.value.trim().toLowerCase()); name.value = '' })
</script>

<template>
  <dialog ref="dialog" aria-labelledby="share-title">
    <div class="stack">
      <h2 id="share-title">Share this case</h2>
      <p>A colleague can read the case and ask questions. Only you can delete it, run it again or share it.</p>
      <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
      <form class="row" @submit.prevent="add">
        <label class="field"><span class="visually-hidden">Username</span>
          <input v-model="name" class="input" placeholder="Username" autocomplete="off" autocapitalize="none" spellcheck="false" required /></label>
        <button class="btn primary" :disabled="busy">Share</button>
      </form>
      <ul v-if="cases.current?.shared_with?.length" class="rows">
        <li v-for="p in cases.current.shared_with" :key="p" class="row">
          <span>{{ p }}</span>
          <button type="button" class="btn" :disabled="busy" :aria-label="`Stop sharing with ${p}`" @click="run(() => cases.unshare(p))">Remove</button>
        </li>
      </ul>
      <button type="button" class="btn plain" @click="dialog?.close()">Close</button>
    </div>
  </dialog>
</template>

<style scoped>
.row { display: flex; align-items: center; justify-content: space-between; gap: 0.6rem; width: 100%; }
.rows > li { padding: 0.5rem 0; }
</style>
