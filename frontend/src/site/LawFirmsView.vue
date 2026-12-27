<script setup lang="ts">
import { BRAND, contactLink } from '@/brand'
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>Know the file before the first meeting</h1>
      <p>A new matter arrives as hundreds of pages, a few photos and an hour of video. {{ BRAND }} reads all of it on your firm’s server and tells you where the accounts do not match, with page and quote.</p>
      <router-link to="/demo" class="btn primary large">Open the demo case</router-link>
    </section>

    <section class="split">
      <h2>Two statements, one evening</h2>
      <div>
        <div class="sheet"><small>statement-hale.docx</small><mark>I left the harbour at half past nine</mark> and drove straight home.</div>
        <div class="sheet"><small>statement-lee.pdf, page 1</small>At about <mark>ten past ten I saw Marcus Hale at Pier 4</mark>.</div>
        <p>This is what a contradiction looks like in the report: both passages, word for word, with their source. In the app, a click opens the page at that sentence. Whether a witness is wrong, mistaken or lying stays your judgement. The software does not offer one.</p>
      </div>
    </section>

    <section class="split">
      <h2>Client files do not leave the firm</h2>
      <div>
        <p>Many firms may not put client documents into a public AI service. {{ BRAND }} runs on a server you own. With local AI, that server needs no internet connection at all.</p>
        <p>Every case is private to the lawyer who opened it. With the Team plan it can be shared with named colleagues, and access can be taken back at any time.</p>
        <p><router-link to="/security">See exactly what is stored and where</router-link></p>
      </div>
    </section>

    <section class="split">
      <h2>What you can use it for</h2>
      <div>
        <ul class="dots">
          <li>Prepare questions for a witness from what they said before, and what others said about the same hour.</li>
          <li>Check whether a police report matches the statements and logs it refers to.</li>
          <li>See what a file does not contain: the camera nobody asked for, the time nobody confirmed.</li>
          <li>Test your own theory. “What if the van was on loan?” gets an answer with what supports it and what speaks against it.</li>
          <li>Hand over a Word report in which every quote that was found in the evidence is highlighted.</li>
        </ul>
        <h3>What it is not</h3>
        <p>It gives no legal advice and does not replace reading the file. AI can miss a passage or misread a scan. Files it could not read are listed, so you know what to open yourself.</p>
        <p><a class="btn" :href="contactLink(`${BRAND} for a law firm`)">Ask about a trial on a closed case</a></p>
      </div>
    </section>
  </div>
</template>
