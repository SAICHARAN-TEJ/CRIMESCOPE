<script setup lang="ts">
import { BRAND, contactLink } from '@/brand'
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>Compare what was claimed with what was recorded</h1>
      <p>Claim form, witness, repair invoice, dash camera. {{ BRAND }} reads them together and points to the passages that do not fit, so your investigators spend their time on the claims that need it.</p>
      <a class="btn primary large" :href="contactLink(`${BRAND} for claims investigation`)">Talk about a pilot</a>
      <router-link to="/demo" class="btn large">See the demo</router-link>
    </section>

    <section class="split">
      <h2>A difference is a question, not an accusation</h2>
      <div>
        <div class="sheet"><small>claim-form.pdf, page 2</small>The car was <mark>parked and empty</mark> when it was hit.</div>
        <div class="sheet"><small>witness-call.mp4, speech transcript</small>[00:41] <mark>The driver got out</mark> and looked at the door.</div>
        <p>{{ BRAND }} shows both passages and stops there. It gives no fraud score and never recommends refusing a claim. People decide, and they can explain why, because every point leads back to a sentence.</p>
      </div>
    </section>

    <section class="split">
      <h2>Fits a regulated company</h2>
      <div>
        <ul class="dots">
          <li>Runs inside your network. With local AI, claim files reach no outside company.</li>
          <li>The Enterprise activity log shows who opened, shared or exported a claim, and whether a line was changed later.</li>
          <li>Files that could not be read are named in the report, so gaps are visible.</li>
          <li>Your administrator adds and removes people. When someone leaves, their cases stay with the company.</li>
        </ul>
        <p>We hold no certificate yet and say so. <router-link to="/security">What we do and do not claim</router-link></p>
      </div>
    </section>

    <section class="split">
      <h2>Start with claims you already know</h2>
      <div>
        <p>Take 20 closed claims where the outcome is known. Run them, and count three things: contradictions it found, contradictions it missed, and points that were wrong. That tells you more than any demo of ours.</p>
      </div>
    </section>
  </div>
</template>
