<script setup lang="ts">
import { ref } from 'vue'
import Icon from './Icon.vue'
import { messageOf, useCases } from '@/store'

const emit = defineEmits<{ started: [id: string] }>()
const cases = useCases()

const MAX_FILES = 20
const MAX_MB = 200
const TYPES = /\.(pdf|docx|txt|md|csv|log|jpe?g|png|gif|webp|mp4|mov|m4v|webm|mkv|avi)$/i

const question = ref('')
const files = ref<File[]>([])
const progress = ref<Record<string, number>>({})
const over = ref(false)
const busy = ref(false)
const problem = ref('')
const picker = ref<HTMLInputElement>()

function add(list: FileList | null | undefined) {
  const refused: string[] = []
  for (const file of list ?? []) {
    if (!TYPES.test(file.name)) refused.push(`${file.name}: this file type cannot be read`)
    else if (file.size === 0) refused.push(`${file.name}: the file is empty`)
    else if (file.size > MAX_MB * 1024 * 1024) refused.push(`${file.name}: larger than ${MAX_MB} MB`)
    else if (files.value.some((f) => f.name === file.name)) refused.push(`${file.name}: already added`)
    else if (files.value.length >= MAX_FILES) refused.push(`${file.name}: a case can have ${MAX_FILES} files`)
    else files.value.push(file)
  }
  problem.value = refused.join('\n')
  if (picker.value) picker.value.value = '' // picking the same file again must work
}

const size = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

async function start() {
  busy.value = true
  problem.value = ''
  try {
    const id = await cases.api().start(files.value, question.value.trim(), (name, p) => (progress.value[name] = p))
    void cases.refresh()
    emit('started', id)
  } catch (e) {
    problem.value = messageOf(e)
    progress.value = {}
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="new-case" @submit.prevent="start">
    <h1>New case</h1>
    <label class="field">
      <span>What do you want to find out?</span>
      <textarea v-model="question" class="input" rows="3" maxlength="2000" :disabled="busy"
        placeholder="For example: who was at the pier after ten?" />
    </label>

    <div class="field">
      <span id="files-label">Evidence</span>
      <button v-if="!busy" type="button" class="drop" :class="{ over }" aria-labelledby="files-label files-hint"
        @click="picker?.click()" @dragover.prevent="over = true" @dragleave="over = false"
        @drop.prevent="over = false; add($event.dataTransfer?.files)">
        <Icon name="upload" :size="26" />
        <strong>Choose files or drop them here</strong>
        <span id="files-hint" class="small soft">PDF, Word, text, photos and video. Up to {{ MAX_MB }} MB each.</span>
      </button>
      <input ref="picker" type="file" multiple hidden @change="add(($event.target as HTMLInputElement).files)" />
      <ul v-if="files.length" class="files">
        <li v-for="(f, i) in files" :key="f.name">
          <span class="name">{{ f.name }}</span>
          <span class="small soft num">{{ busy ? `${progress[f.name] ?? 0}%` : size(f.size) }}</span>
          <button v-if="!busy" type="button" class="icon-btn" :aria-label="`Remove ${f.name}`" @click="files.splice(i, 1)">
            <Icon name="close" :size="16" />
          </button>
          <progress v-else :value="progress[f.name] ?? 0" max="100" :aria-label="`Uploading ${f.name}`" />
        </li>
      </ul>
    </div>

    <p v-if="problem" class="note bad lines" role="alert">{{ problem }}</p>
    <div class="go">
      <button class="btn primary large" :disabled="busy || !files.length">{{ busy ? 'Uploading' : 'Start case' }}</button>
      <p class="small soft">Evidence is sent to the AI service your administrator chose.</p>
    </div>
  </form>
</template>

<style scoped>
.new-case { display: grid; gap: 1.75rem; width: min(40rem, 100%); margin: 0 auto; }
.drop {
  display: grid; justify-items: center; gap: 0.35rem; width: 100%; padding: 2.5rem 1rem;
  border: 1.5px dashed var(--line); border-radius: var(--r-l); background: none; transition: background 0.15s, border-color 0.15s;
}
.drop svg { color: var(--blue); margin-bottom: 0.25rem; }
.drop strong { font-weight: 500; }
.drop:hover, .drop.over { border-color: var(--blue); background: var(--blue-soft); }
.files li { display: grid; grid-template-columns: 1fr auto auto; align-items: center; gap: 0 0.75rem; min-height: 3rem; border-bottom: 1px solid var(--line); }
.files .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.files progress { grid-column: 1 / -1; width: 100%; height: 3px; accent-color: var(--blue-fill); }
.lines { white-space: pre-line; }
.go { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem 1.25rem; }
</style>
