<script setup lang="ts">
import { BRAND, SOURCE_URL } from '@/brand'
import Claim from '@/site/Claim.vue'
import DataMap from '@/site/DataMap.vue'
import Statements from '@/site/Statements.vue'
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>See where the accounts differ, down to the line</h1>
      <p>{{ BRAND }} is evidence analysis software for your own server. It reads the statements, scans, photos and video of a case, finds what does not match, builds the timeline, and shows the line behind every finding.</p>
      <div class="go">
        <router-link to="/demo" class="btn primary large">Open the demo case</router-link>
        <router-link to="/timeline-maker" class="btn large">Make a timeline for free</router-link>
      </div>
    </section>
    <Statements />

    <section class="part first">
      <h2 class="head">Our claims, with the proof beside them</h2>
      <Claim>
        <h3>A quote is either in your evidence, or it is marked as missing</h3>
        <p>AI writes the findings. Ordinary code then looks up each quote in the original text, word for word. An invented quote cannot pass, however convincing it sounds.</p>
        <template #proof><p><strong>Read the check.</strong> It is the class Corpus in <a :href="`${SOURCE_URL}/blob/main/backend/app/engine/agents/verify.py`">verify.py</a></p></template>
      </Claim>
      <Claim>
        <h3>With local AI, evidence has no way out of your server</h3>
        <p>The AI model runs on your own graphics card. The parts that hold evidence are on a network without a route to the internet. We never see a case, and there is nothing to send us.</p>
        <template #proof><p><strong>Try it on your server.</strong> This must fail:</p><pre class="term" tabindex="0">docker compose exec pipeline \
  curl -m 5 https://example.com</pre></template>
      </Claim>
      <Claim>
        <h3>It found all 6 contradictions we had hidden, and 10 that are not worth listing</h3>
        <p>That was in 12 runs on made-up cases. A person throws the weak ones out in a minute. An earlier run missed one of the six, so it saves reading time and does not replace reading.</p>
        <template #proof><p><strong>See all results,</strong> also the bad ones: <router-link to="/test-results">how we tested</router-link></p></template>
      </Claim>
      <Claim>
        <h3>It never says who lied</h3>
        <p>When two people differ, it shows both lines and stops. Asked whether somebody is guilty, it answers that the evidence alone cannot decide that.</p>
        <template #proof><p><strong>Ask it yourself</strong> in the <router-link to="/demo">demo case</router-link>, which runs in your browser.</p></template>
      </Claim>
      <Claim>
        <h3>A stolen password does not open a case</h3>
        <p>Everybody signs in with a passkey, or with a password and a code from an app. Administrators never learn anybody’s password.</p>
        <template #proof><p><strong>Compare it with the standards:</strong> <a :href="`${SOURCE_URL}/blob/main/docs/SECURITY.md`">our security design</a>, checked against OWASP ASVS 5.0 and NIST SP 800-63B-4</p></template>
      </Claim>
    </section>

    <section class="part">
      <h2 class="head">Everything stays inside your walls</h2>
      <DataMap />
      <p><router-link to="/security">What is stored, what leaves, and what we do not claim</router-link></p>
    </section>

    <section class="part">
      <h2 class="head">Who works with it</h2>
      <ul class="who">
        <li><h3><router-link to="/law-firms">Law firms</router-link></h3><p>Know where a new file contradicts itself before the first meeting, without sending client documents to an AI company.</p></li>
        <li><h3><router-link to="/investigators">Private investigators</router-link></h3><p>Turn statements, logs, photos and phone video into a timeline that your client can check line by line.</p></li>
        <li><h3><router-link to="/insurance">Claims investigation</router-link></h3><p>Put what was claimed beside what was recorded. No fraud score, only the two passages.</p></li>
      </ul>
    </section>

    <section class="part">
      <h2 class="head">Free for up to 3 people</h2>
      <p class="big">The analysis is the same in every plan. Larger teams pay for sharing cases, Word reports and a record of who did what.</p>
      <div class="go">
        <router-link to="/install" class="btn primary large">Install it</router-link>
        <router-link to="/pricing" class="btn large">See prices</router-link>
      </div>
    </section>
  </div>
</template>

<style scoped>
.first { margin-top: clamp(2.5rem, 7vh, 4.5rem); border-top: 0; }
.first .head { margin-bottom: 0.5rem; }
.who { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 2.5rem; }
.who h3 { font-size: 1.1875rem; margin-bottom: 0.35rem; }
.who p { color: var(--ink-2); line-height: 1.55; }
@media (max-width: 52rem) { .who { grid-template-columns: minmax(0, 1fr); gap: 1.5rem; } }
</style>
