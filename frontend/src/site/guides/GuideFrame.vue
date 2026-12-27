<script setup lang="ts">
import { GUIDES } from '../pages'

const props = defineProps<{ path: string }>()
const guide = GUIDES.find((g) => g.path === props.path)!
const others = GUIDES.filter((g) => g.path !== props.path)
const day = new Date(guide.changed + 'T00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
</script>

<template>
  <article class="wrap">
    <nav class="crumbs small" aria-label="Where you are"><router-link to="/guides">Guides</router-link></nav>
    <header class="lead">
      <h1>{{ guide.heading }}</h1>
      <p><slot name="answer" /></p>
      <p class="small soft">Last checked on <time :datetime="guide.changed">{{ day }}</time></p>
    </header>
    <div class="text"><slot /></div>
    <aside class="part more">
      <h2 class="head">More guides</h2>
      <ul><li v-for="g in others" :key="g.path"><router-link :to="g.path">{{ g.heading }}</router-link></li></ul>
    </aside>
  </article>
</template>

<style scoped>
.crumbs { padding-top: 1.5rem; }
.lead { padding-top: 1rem; }
.lead h1 { max-width: 24ch; font-size: clamp(2rem, 4.4vw, 3.25rem); }
.lead > p.small { margin-top: 0.75rem; font-size: 0.9375rem; }
.more { margin-top: 3rem; }
.more ul { display: grid; gap: 0.6rem; font-size: 1.0625rem; }
</style>
