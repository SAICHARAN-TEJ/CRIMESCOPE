<script setup lang="ts">
import { BRAND, SOURCE_URL } from '@/brand'
import DataMap from './DataMap.vue'
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>Your evidence stays on your server</h1>
      <p>{{ BRAND }} is software you install, not a service you upload to. With local AI, the containers that hold evidence have no route to the internet.</p>
    </section>
    <DataMap />

    <section class="split">
      <h2>What leaves the server</h2>
      <div>
        <h3>With local AI: nothing</h3>
        <p>Reading, transcribing, analysing and answering all happen on your hardware. You can check this yourself. This command must fail:</p>
        <pre class="term" tabindex="0">docker compose exec pipeline curl -m 5 https://example.com</pre>
        <h3>With a cloud AI service: text and pictures</h3>
        <p>Evidence text, photos and video frames go to the service you choose, under your contract with it. Audio is transcribed on your server in both cases. Check first that you are allowed to send this evidence.</p>
        <h3>To us: nothing, in any plan</h3>
        <p>No files, no usage numbers and no error reports. The licence is a signed text that your server checks by itself.</p>
      </div>
    </section>

    <section class="split">
      <h2>How cases are protected</h2>
      <div>
        <ul class="dots">
          <li>One door: only the HTTPS entrance can be reached from the network. Databases and file storage cannot.</li>
          <li>Each case belongs to one person. For everybody else it looks as if it did not exist, until the owner shares it.</li>
          <li>Everybody signs in with a passkey, or with a password and a code from an app. Codes work once.</li>
          <li>Passwords are stored with Argon2id, and 46,000 known leaked ones are refused.</li>
          <li>A copied session cookie ends the session. A removed person is signed out at once.</li>
          <li>The app’s own database account cannot change tables or rewrite the activity log.</li>
          <li>Uploaded files are opened in a separate container that has no system privileges.</li>
          <li>Text inside the evidence is treated as data. An instruction hidden in a document is not followed as an order.</li>
          <li>Each file gets a SHA-256 fingerprint when it arrives, so a later change can be shown.</li>
          <li>Deleting a case deletes its files, text, connections, report and questions.</li>
        </ul>
      </div>
    </section>

    <section class="split">
      <h2>Who did what</h2>
      <div>
        <p>The activity log of the Enterprise plan records who signed in and who opened, shared, exported or deleted a case. Each line is sealed with the one before it, so changing or removing a line breaks the chain.</p>
        <p>Somebody with full control of the database could rebuild the whole chain. Download the log regularly and keep the copy elsewhere, and that shows too.</p>
      </div>
    </section>

    <section class="split">
      <h2>What we do not claim</h2>
      <div>
        <p>We hold no security certificate, and no outside firm has tested {{ BRAND }} yet. The source code is public, so your own specialists can read what it does before you install it.</p>
        <p>Disks are not encrypted by {{ BRAND }}. Use the disk encryption of your server, and encrypt backups.</p>
        <p>Read the <a :href="`${SOURCE_URL}/blob/main/docs/SECURITY.md`">full security design</a> with its known limits.</p>
        <p>Found a weakness? <a :href="`${SOURCE_URL}/security/advisories/new`">Report it privately on GitHub</a>, please not in a public issue.</p>
      </div>
    </section>
  </div>
</template>
