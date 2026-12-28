<script setup lang="ts">
import { BRAND, SOURCE_URL } from '@/brand'
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>One command on your own server</h1>
      <p>For an administrator who knows Docker, this takes under an hour. Most of that is downloading.</p>
    </section>

    <section class="split">
      <h2>What you need</h2>
      <div>
        <ul class="dots">
          <li>A Linux server with Docker and the compose plugin</li>
          <li>4 processor cores, 16 GB of memory and 60 GB of disk space, plus room for evidence</li>
          <li>For local AI: an NVIDIA card with at least 8 GB, its driver and the NVIDIA container toolkit</li>
          <li>For cloud AI instead: a key from OpenRouter</li>
        </ul>
      </div>
    </section>

    <section class="split">
      <h2>Install</h2>
      <div>
        <h3>With local AI</h3>
        <pre class="term" tabindex="0">git clone {{ SOURCE_URL }}
cd CRIMESCOPE
scripts/install.sh --address evidence.example.com \
    --admin ana.berger --ai local</pre>
        <h3>With a cloud AI service</h3>
        <pre class="term" tabindex="0">scripts/install.sh --address evidence.example.com \
    --admin ana.berger --ai cloud --ai-key-file openrouter-key.txt</pre>
        <p>The script makes random passwords, writes them to <code>.env</code> and starts everything. It prints the address when it is ready. Running it again changes nothing that already works.</p>
      </div>
    </section>

    <section class="split">
      <h2>HTTPS</h2>
      <div>
        <p>By default the server makes its own certificate, which browsers warn about once. For a public address, add <code>--tls you@example.com</code> to get one from Let’s Encrypt. To use your own, put the files in <code>certs</code> and add <code>--tls "/certs/site.crt /certs/site.key"</code>.</p>
      </div>
    </section>

    <section class="split">
      <h2>Add a licence</h2>
      <div>
        <p>Put the line you received into <code>.env</code> and restart. {{ BRAND }} checks the signature itself, offline.</p>
        <pre class="term" tabindex="0">LICENCE_KEY=eyJhbGciOiJFZERTQSIs…</pre>
        <pre class="term" tabindex="0">docker compose up -d</pre>
      </div>
    </section>

    <section class="split">
      <h2>Back up and update</h2>
      <div>
        <pre class="term" tabindex="0">scripts/backup.sh /mnt/backups
git pull
scripts/install.sh</pre>
        <p>The backup stops the system for the time of the copy, so all parts fit together. It contains evidence in readable form: store it encrypted. <code>scripts/backup.sh --restore</code> puts it back.</p>
      </div>
    </section>

    <section class="split">
      <h2>Without internet</h2>
      <div>
        <p>With the Enterprise plan you receive one folder with all programs and the AI model, about 14 GB. Copy it to the server, check the fingerprints, and run the same script.</p>
        <pre class="term" tabindex="0">sha256sum -c SHA256SUMS
scripts/install.sh --address 10.0.0.5 --admin ana.berger --ai local</pre>
      </div>
    </section>
  </div>
</template>

<style scoped>
code { font: 0.9em ui-monospace, "Cascadia Mono", Consolas, monospace; }
</style>
