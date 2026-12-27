<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import Icon from './Icon.vue'
import { messageOf, useCases } from '@/store'
import type { Message, Person } from '@/types'

defineEmits<{ close: [] }>()
const cases = useCases()
const id = cases.current!.job_id

const people = ref<Person[]>([])
const who = ref('') // empty is the case as a whole
const text = ref('')
const busy = ref(false)
const problem = ref('')
const log = ref<HTMLElement>()
const field = ref<HTMLTextAreaElement>()
const talks = ref<Record<string, { id?: string; messages: Message[] }>>({
  '': { id: cases.current!.conversation?.id, messages: [...(cases.current!.conversation?.messages ?? [])] },
})
const talk = () => (talks.value[who.value] ??= { messages: [] })
const toEnd = () => nextTick(() => log.value?.scrollTo({ top: log.value.scrollHeight }))

onMounted(async () => {
  field.value?.focus()
  void toEnd()
  people.value = await cases.api().people(id).catch(() => [])
})

async function ask() {
  const message = text.value.trim()
  if (!message || busy.value) return
  const current = talk()
  const person = who.value
  busy.value = true
  problem.value = ''
  text.value = ''
  current.messages.push({ role: 'user', content: message })
  void toEnd()
  try {
    const answer = await cases.api().ask(id, message, current.id, person || undefined)
    current.id = answer.conversation_id
    current.messages.push({ role: 'assistant', content: answer.message })
  } catch (e) {
    problem.value = messageOf(e)
    current.messages.pop()
    text.value = message
  } finally {
    busy.value = false
    void toEnd()
  }
}
</script>

<template>
  <aside class="ask" aria-label="Ask about this case">
    <header>
      <h2>Ask</h2>
      <button type="button" class="icon-btn" aria-label="Close" @click="$emit('close')"><Icon name="close" /></button>
    </header>
    <label v-if="people.length" class="field who">
      <span class="visually-hidden">Who to ask</span>
      <select v-model="who" class="input" @change="toEnd">
        <option value="">About the whole case</option>
        <option v-for="p in people" :key="p.persona_id" :value="p.persona_id">What is known about {{ p.name }}</option>
      </select>
    </label>
    <div ref="log" class="log" role="log">
      <p v-if="!talk().messages.length" class="soft">
        {{ who ? 'Answers use only what the evidence says about this person. They are not the person’s own words.' : 'Ask anything about the evidence. Answers name the source they come from.' }}
      </p>
      <p v-for="(m, i) in talk().messages" :key="i" :class="m.role">{{ m.content }}</p>
      <p v-if="busy" class="soft">Reading the evidence</p>
    </div>
    <p v-if="problem" class="note bad" role="alert">{{ problem }}</p>
    <form @submit.prevent="ask">
      <textarea ref="field" v-model="text" class="input" rows="1" maxlength="4000" aria-label="Question" placeholder="Question"
        @keydown.enter.exact.prevent="ask" @keydown.esc="$emit('close')" />
      <button class="btn primary round" :disabled="busy || !text.trim()" aria-label="Ask"><Icon name="send" /></button>
    </form>
  </aside>
</template>

<style scoped>
.ask { display: flex; flex-direction: column; gap: 0.9rem; height: 100%; padding: 1rem 1.25rem 1.25rem; background: var(--bg); }
header { display: flex; align-items: center; justify-content: space-between; }
.log { flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column; gap: 1rem; padding: 0.25rem 0; }
.user, .assistant { white-space: pre-wrap; overflow-wrap: anywhere; }
.user { align-self: flex-end; max-width: 88%; padding: 0.55rem 0.95rem; border-radius: 1.15rem 1.15rem 0.35rem 1.15rem; background: var(--blue-fill); color: #fff; }
form { display: flex; align-items: flex-end; gap: 0.5rem; }
form textarea { min-height: 2.75rem; max-height: 9rem; border-radius: 1.4rem; padding-inline: 1.1rem; field-sizing: content; resize: none; }
.round { width: 2.75rem; min-height: 2.75rem; padding: 0; flex: none; }
</style>
