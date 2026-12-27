<script setup lang="ts">
import { BRAND } from '@/brand'

const LINES = [
  ['21:28', 'The van with plate KTW 191 leaves the yard', 'gate-log.txt'],
  ['22:02', 'The same van comes back', 'gate-log.txt'],
  ['about 22:10', 'A guard sees two people load fuel cans', 'statement-lee.pdf, page 1'],
  ['22:19', 'The van leaves again', 'gate-log.txt'],
]
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>From a box of evidence to a timeline</h1>
      <p>Statements, gate logs, photos and phone video rarely tell the story in order. {{ BRAND }} puts it in order and keeps the source next to every line, so your client can check your work.</p>
      <router-link to="/demo" class="btn primary large">Open the demo case</router-link>
    </section>

    <section class="split">
      <h2>One evening, three sources</h2>
      <div>
        <ol class="line">
          <li v-for="[t, what, from] in LINES" :key="t + what"><strong class="num">{{ t }}</strong><span>{{ what }}<small class="soft">{{ from }}</small></span></li>
        </ol>
        <p>Similar names and plates are kept apart. KTW 191 and KTW 192 stay two vehicles, because joining the wrong two costs you more than listing one twice.</p>
      </div>
    </section>

    <section class="split">
      <h2>Made for mixed evidence</h2>
      <div>
        <ul class="dots">
          <li><strong>Video:</strong> speech is written down with times, and still frames are described.</li>
          <li><strong>Photos:</strong> signs, number plates and visible objects are listed. Faces are never matched to names.</li>
          <li><strong>Scans and PDF:</strong> pages without text are read as pictures.</li>
          <li><strong>Word and text files:</strong> read in full, not just the first pages.</li>
        </ul>
        <p>Each file gets a fingerprint on arrival. If someone asks later whether it was changed, compare the fingerprint.</p>
      </div>
    </section>

    <section class="split">
      <h2>Free while you work alone</h2>
      <div>
        <p>The Community plan has the full analysis for up to 3 people. It runs on a good laptop with an NVIDIA card with 8 GB, so sensitive jobs never touch a cloud.</p>
        <p>The Team plan adds shared cases and a Word report for clients.</p>
        <p><router-link to="/pricing" class="btn">Compare the plans</router-link></p>
        <p class="soft">You are responsible for collecting evidence lawfully. {{ BRAND }} does not search for people and does not collect anything itself.</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.line li { display: grid; grid-template-columns: 7rem minmax(0, 1fr); gap: 1rem; padding: 0.8rem 0; border-top: 1px solid var(--line); }
.line li:first-child { border-top: 0; padding-top: 0; }
.line small { display: block; font-size: 0.875rem; }
</style>
