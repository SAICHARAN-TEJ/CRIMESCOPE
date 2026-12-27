<script setup lang="ts">
/** What runs where. The wall is the point, so it is the only strong line. */
const INSIDE = [
  ['Web app', 'where people sign in'],
  ['Readers', 'open PDF, Word, photos, video and speech'],
  ['Local AI', 'a language model on your graphics card'],
  ['Storage', 'files, text, connections, reports'],
]
</script>

<template>
  <figure class="map">
    <div class="people"><strong>Your people</strong><span>any browser in your network</span></div>
    <div class="door"><span>HTTPS</span></div>
    <div class="server">
      <strong>Your server</strong>
      <ul><li v-for="[name, text] in INSIDE" :key="name"><b>{{ name }}</b><span>{{ text }}</span></li></ul>
    </div>
    <div class="wall"><span>No connection</span></div>
    <div class="net"><strong>The internet</strong><span>including us</span></div>
    <figcaption class="visually-hidden">Your people reach your server over HTTPS. The web app, readers, local AI and storage run on that server. There is no connection from it to the internet.</figcaption>
  </figure>
</template>

<style scoped>
.map { display: grid; grid-template-columns: 1fr 5rem 2.6fr 7rem 1fr; align-items: center; margin-block: 1rem 2rem; }
.people, .net { display: grid; justify-items: center; text-align: center; }
.people span, .net span, li span { color: var(--ink-2); font-size: 0.9375rem; }
.net { opacity: 0.75; }
.server { padding: clamp(1.25rem, 2.5vw, 2rem); border: 3px solid var(--ink); border-radius: var(--r-l); }
.server ul { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.1rem 1.5rem; margin-top: 1rem; }
li { display: grid; align-content: start; }
li b { font-weight: 600; }
.door, .wall { position: relative; display: grid; place-items: center; height: 100%; font-size: 0.875rem; }
.door::before, .wall::before { content: ""; position: absolute; inset: 50% 0 auto; border-top: 2px solid var(--ink); }
.wall::before { border-top: 2px dashed var(--ink-2); right: 40%; }
.door span, .wall span { position: relative; margin-bottom: 2.4rem; color: var(--ink-2); white-space: nowrap; }
@media (max-width: 60rem) {
  .map { grid-template-columns: minmax(0, 1fr); }
  .door, .wall { height: 4rem; }
  .door::before, .wall::before { inset: 0 auto 0 50%; border-top: 0; border-left: 2px solid var(--ink); }
  .wall::before { border-left: 2px dashed var(--ink-2); bottom: 45%; }
  .door span, .wall span { margin: 0 0 0 9rem; }
}
@media (max-width: 30rem) { .server ul { grid-template-columns: minmax(0, 1fr); } }
</style>
