<script setup lang="ts">
import { computed, ref } from 'vue'
import { BRAND } from '@/brand'
import { asCsv, clock, inOrder, readStatement, type Entry } from '@/timeline'

const EXAMPLE = [
  { name: 'Lee', text: 'On 14 March 2026 I had the evening shift. About ten past ten at night I was taking the bins out.\nA white van stood by the gate. It left at 10:26 pm.' },
  { name: 'Gate log', text: '2026-03-14\n21:28 van out\n22:04 van in\n22:26 van out' },
]
const files = ref([{ name: 'Statement 1', text: '' }])
const flipped = ref<Set<string>>(new Set())
const key = (e: Entry) => `${e.source}|${e.line}|${e.text}`

const entries = computed(() => {
  let id = 0
  return inOrder(files.value.flatMap((f) => {
    const found = readStatement(f.name || 'No name', f.text, id)
    id += found.length
    return found.map((e) => (flipped.value.has(key(e)) ? { ...e, minutes: (e.minutes! + 720) % 1440 } : e))
  }))
})
function flip(e: Entry) {
  const next = new Set(flipped.value)
  if (!next.delete(key(e))) next.add(key(e))
  flipped.value = next
}
function save() {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\ufeff' + asCsv(entries.value)], { type: 'text/csv' }))
  link.download = 'timeline.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}
const example = () => { files.value = EXAMPLE.map((f) => ({ ...f })); flipped.value = new Set() }
const day = (d: string) => (d ? new Date(d + 'T00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }) : 'No date given')
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>Free legal timeline maker</h1>
      <p>Paste statements, notes or logs. Every sentence with a time goes into one timeline, with its source and line. Your text stays in this browser: turn off your internet connection and it still works.</p>
    </section>

    <section class="tool">
      <div class="in">
        <div v-for="(f, i) in files" :key="i" class="file">
          <div class="bar">
            <label><span class="visually-hidden">Name of the source</span><input v-model="f.name" class="input" maxlength="60" /></label>
            <button v-if="files.length > 1" type="button" class="btn plain" :aria-label="`Remove ${f.name}`" @click="files.splice(i, 1)">Remove</button>
          </div>
          <label><span class="visually-hidden">Text of {{ f.name }}</span><textarea v-model="f.text" class="input" rows="7" placeholder="Paste the text here" /></label>
        </div>
        <div class="go">
          <button type="button" class="btn" @click="files.push({ name: `Statement ${files.length + 1}`, text: '' })">Add another source</button>
          <button type="button" class="btn plain" @click="example">Fill in an example</button>
        </div>
      </div>

      <div class="out" aria-live="polite">
        <p v-if="!entries.length" class="soft">The timeline appears here. It understands 22:04, 9.30 pm, “half past nine” and dates such as 14 March 2026. A date like 03/04/2026 is left out, because it is a different day in London and New York.</p>
        <template v-else>
          <ol>
            <template v-for="(e, i) in entries" :key="key(e)">
              <li v-if="i === 0 || e.date !== entries[i - 1].date" class="day">{{ day(e.date) }}</li>
              <li>
                <span class="time num">{{ clock(e.minutes!) }}</span>
                <span>{{ e.text }}<small class="soft">{{ e.source }}, line {{ e.line }}
                  <button v-if="e.halfDay" type="button" class="flip" @click="flip(e)">Morning or evening? Change</button></small></span>
              </li>
            </template>
          </ol>
          <button type="button" class="btn primary" @click="save">Save for Excel or Word</button>
        </template>
      </div>
    </section>

    <section class="part">
      <div class="text">
        <h2>How to make a legal timeline</h2>
        <ol class="nums">
          <li>Paste each statement, log or note as its own source, and name it. The name appears beside every line.</li>
          <li>Go through the lines marked “Morning or evening?” and settle them. “Half past nine” can be either.</li>
          <li>Save it for Excel, delete what does not matter, and add page numbers. Our <router-link to="/guides/case-chronology">free chronology template</router-link> has the columns lawyers use.</li>
        </ol>
        <h2>What it does not do</h2>
        <p>It finds times by simple rules, not by AI. It misses “just before dinner”, does not read PDF files or photos, and does not notice when two people contradict each other.</p>
        <p>{{ BRAND }} does those things, on your own server. <router-link to="/demo">See it in the demo case</router-link>, or read <router-link to="/guides/case-chronology">how to build a chronology that holds up</router-link>.</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.tool { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2rem; padding-bottom: 3rem; }
.in { display: grid; gap: 1.25rem; align-content: start; }
.file { display: grid; gap: 0.5rem; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.bar .input { font-weight: 600; }
.go { margin-top: 0; }
.out { padding: clamp(1.1rem, 3vw, 1.75rem); border-radius: var(--r-l); background: var(--bg-soft); align-self: start; }
.out li { display: grid; grid-template-columns: 4rem minmax(0, 1fr); gap: 0.75rem; padding: 0.7rem 0; border-top: 1px solid var(--line); }
.out .day { display: block; font-weight: 600; border-top: 0; padding: 0.75rem 0 0.35rem; }
.out .day:first-child { padding-top: 0; }
.day + li { border-top: 0; }
.time { font-weight: 600; }
small { display: block; margin-top: 0.15rem; font-size: 0.875rem; }
.flip { border: 0; background: none; padding: 0; margin-left: 0.4rem; color: var(--blue); text-decoration: underline; text-underline-offset: 0.2em; }
.out .btn { margin-top: 1rem; }
@media (max-width: 52rem) { .tool { grid-template-columns: minmax(0, 1fr); } }
</style>
