<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { findQuote, splitAtQuote } from '@/quotes'
import { messageOf, useCases } from '@/store'
import type { EvidenceFile } from '@/types'

const props = defineProps<{ files: EvidenceFile[]; target: { quote: string; source: string } | null }>()
const cases = useCases()
const problem = ref('')
const index = ref(0)
const page = ref<HTMLElement>()

const sections = computed(() => cases.sections ?? [])
const section = computed(() => sections.value[index.value])
const parts = computed(() => splitAtQuote(section.value?.text ?? '', props.target?.quote ?? ''))
const KINDS: Record<string, string> = { pdf: 'PDF', docx: 'Word document', text: 'Text', image: 'Photo', video: 'Video' }

async function goToQuote() {
  problem.value = ''
  if (!props.target) return
  const found = findQuote(sections.value, props.target.quote, props.target.source)
  if (found < 0) {
    problem.value = 'These exact words were not found in the evidence.'
    return
  }
  index.value = found
  await nextTick()
  page.value?.querySelector('mark')?.scrollIntoView({ block: 'center' })
}

async function load() {
  try {
    await cases.loadSections()
    await goToQuote()
  } catch (e) {
    problem.value = messageOf(e)
  }
}
onMounted(load)
watch(() => props.target, goToQuote)
</script>

<template>
  <div class="evidence">
    <section>
      <h2>Files</h2>
      <ul class="rows files">
        <li v-for="f in files" :key="f.filename">
          <strong>{{ f.filename }}</strong>
          <span v-if="f.error" class="bad-text">{{ f.error }}</span>
          <template v-else>
            <span class="soft">{{ KINDS[f.kind ?? ''] ?? 'File' }}</span>
            <details class="small soft"><summary>Fingerprint</summary><code>{{ f.sha256 }}</code><br />SHA-256 of the file as it was received. The same file always gives the same value.</details>
          </template>
          <span v-for="n in f.notes" :key="n" class="small soft">{{ n }}</span>
        </li>
      </ul>
    </section>

    <section>
      <h2>What was read</h2>
      <p v-if="problem" class="note warn" role="alert">{{ problem }}</p>
      <p v-if="!cases.sections && !problem" class="soft">Loading</p>
      <template v-else-if="sections.length">
        <label class="field">
          <span class="visually-hidden">Section</span>
          <select v-model="index" class="input"><option v-for="(s, i) in sections" :key="i" :value="i">{{ s.source || `Section ${i + 1}` }}</option></select>
        </label>
        <div ref="page" class="page" tabindex="0" role="region" :aria-label="section?.source">{{ parts[0] }}<mark v-if="parts[1]">{{ parts[1] }}</mark>{{ parts[2] }}</div>
      </template>
      <p v-else-if="cases.sections" class="soft">No text was read from this case.</p>
    </section>
  </div>
</template>

<style scoped>
.evidence { display: grid; gap: 2.5rem; }
h2 { margin-bottom: 1rem; }
.files li { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 0.9rem; padding: 0.75rem 0; }
.files strong { font-weight: 500; overflow-wrap: anywhere; }
.files details { flex-basis: 100%; }
.files summary { width: fit-content; cursor: pointer; }
.files code { overflow-wrap: anywhere; }
.bad-text { color: var(--red); }
.page {
  margin-top: 0.75rem; max-height: 34rem; overflow: auto; padding: clamp(1.25rem, 4vw, 2.5rem);
  border-radius: var(--r-m); background: var(--bg-soft); font-size: 1.0625rem; line-height: 1.75; white-space: pre-wrap; overflow-wrap: anywhere;
}
</style>
