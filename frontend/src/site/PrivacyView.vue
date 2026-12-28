<script setup lang="ts">
import { BRAND, PAYPAL_LINK } from '@/brand'
</script>

<template>
  <div class="wrap">
    <section class="lead"><h1>Privacy</h1></section>
    <section class="split">
      <h2>This website</h2>
      <div>
        <p>It sets no cookies and uses no analytics, advertising or outside fonts. The demo case runs in your browser and sends nothing.</p>
        <p>The website is hosted by Cloudflare, which processes technical data such as your IP address to deliver the pages.</p>
        <p>If you came here from one of our ads and write to us, the e-mail contains the name of that ad. You see it before you send it and can delete it.</p>
        <p v-if="PAYPAL_LINK">If you buy a licence, PayPal handles the payment under its own privacy terms. PayPal tells us your name, e-mail address and what you paid. We never see your card number.</p>
        <p>If you write to us, we use your message only to answer it. Issues on GitHub are public.</p>
      </div>
    </section>
    <section class="split">
      <h2>The software</h2>
      <div>
        <p>{{ BRAND }} runs on the server of the organisation that installed it. That organisation decides what is stored and for how long, and answers questions about it. The software sends us no data.</p>
      </div>
    </section>
  </div>
</template>
