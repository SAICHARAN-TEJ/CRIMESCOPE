<script setup lang="ts">
import { GUIDES } from './pages'
</script>

<template>
  <div class="wrap">
    <section class="lead">
      <h1>Guides for people who work with evidence</h1>
      <p>Short, checked against the sources, and useful without our software.</p>
    </section>
    <ul class="rows list">
      <li v-for="g in GUIDES" :key="g.path"><h2><router-link :to="g.path">{{ g.heading }}</router-link></h2><p>{{ g.description }}</p></li>
      <li><h2><router-link to="/timeline-maker">Free legal timeline maker</router-link></h2><p>Paste statements and logs, get one timeline with the source of every line. Works without an internet connection.</p></li>
    </ul>
  </div>
</template>

<style scoped>
.list { max-width: 44rem; padding-bottom: 3rem; }
h2 { font-size: 1.3125rem; }
p { margin-top: 0.3rem; color: var(--ink-2); }
</style>
