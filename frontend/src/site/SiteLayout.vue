<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { BRAND, contactLink, SOURCE_URL } from '@/brand'
import Icon from '@/components/Icon.vue'
import '@/styles/site.css'

const open = ref(false)
const route = useRoute()
watch(() => route.path, () => { open.value = false })
</script>

<template>
  <div class="site">
    <a class="skip" href="#content">Skip to content</a>
    <header class="top">
      <router-link to="/" class="brand">{{ BRAND }}</router-link>
      <button type="button" class="icon-btn menu" :aria-expanded="open" aria-controls="site-nav" :aria-label="open ? 'Close menu' : 'Open menu'" @click="open = !open"><Icon :name="open ? 'close' : 'menu'" /></button>
      <nav id="site-nav" aria-label="Main" :class="{ open }">
        <router-link to="/test-results">Test results</router-link>
        <router-link to="/security">Security</router-link>
        <router-link to="/pricing">Pricing</router-link>
        <router-link to="/guides">Guides</router-link>
        <router-link to="/demo" class="btn primary">Open the demo</router-link>
      </nav>
    </header>

    <main id="content" tabindex="-1"><router-view /></main>

    <footer>
      <nav aria-label="All pages">
        <div>
          <h2>Product</h2>
          <router-link to="/demo">Demo case</router-link>
          <router-link to="/test-results">Test results</router-link>
          <router-link to="/security">Security</router-link>
          <router-link to="/pricing">Pricing</router-link>
        </div>
        <div>
          <h2>Made for</h2>
          <router-link to="/law-firms">Law firms</router-link>
          <router-link to="/investigators">Private investigators</router-link>
          <router-link to="/insurance">Claims investigation</router-link>
        </div>
        <div>
          <h2>Free to use</h2>
          <router-link to="/timeline-maker">Timeline maker</router-link>
          <router-link to="/guides/compare-witness-statements">Comparing statements</router-link>
          <router-link to="/guides/case-chronology">Case chronology</router-link>
          <router-link to="/guides/prior-inconsistent-statement">Impeaching a witness</router-link>
          <router-link to="/guides/ai-attorney-client-privilege">AI and privilege</router-link>
        </div>
        <div>
          <h2>Run it</h2>
          <router-link to="/install">Install</router-link>
          <a :href="SOURCE_URL">Source code</a>
          <a :href="contactLink('A question about ' + BRAND)">Contact</a>
        </div>
      </nav>
      <p class="small soft">Free software under the AGPL-3.0 licence. Commercial licences are available. All cases shown are invented. <router-link to="/privacy">Privacy</router-link></p>
    </footer>
  </div>
</template>

<style scoped>
.site { overflow-x: clip; }
.skip { position: absolute; left: -999rem; z-index: 50; }
.skip:focus { left: 1rem; top: 1rem; padding: 0.6rem 1rem; border-radius: var(--r-m); background: var(--bg-raised); box-shadow: var(--shadow); }
.top, footer { width: min(74rem, 100%); margin-inline: auto; padding-inline: var(--side); }
.top { position: relative; z-index: 10; display: flex; align-items: center; justify-content: space-between; padding-block: 1rem; }
.top nav { display: flex; align-items: center; gap: 1.75rem; }
.top nav a:not(.btn) { color: var(--ink); }
.top nav a.router-link-active:not(.btn) { text-decoration: underline; text-underline-offset: 0.4em; text-decoration-thickness: 2px; }
.brand { font: 640 1.25rem/1.5 var(--font-head); color: var(--ink); }
.brand:hover { text-decoration: none; }
.menu { display: none; }
footer { margin-top: clamp(3rem, 8vh, 6rem); padding-block: 3rem; border-top: 1px solid var(--line); display: grid; gap: 2.5rem; }
footer nav { display: grid; grid-template-columns: repeat(4, minmax(0, 13rem)); gap: 2rem; }
footer nav div { display: grid; gap: 0.5rem; align-content: start; }
footer h2 { font-size: 0.9375rem; margin-bottom: 0.25rem; }
footer nav a { width: fit-content; color: var(--ink-2); font-size: 0.9375rem; }
@media (max-width: 44rem) {
  .menu { display: inline-grid; }
  .top nav { display: none; }
  .top nav.open { position: absolute; inset: 100% var(--side) auto; display: grid; gap: 1rem; padding: 1.25rem; border-radius: var(--r-l); background: var(--bg-raised); box-shadow: var(--shadow); }
  footer nav { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
