<script setup lang="ts">
import Workspace from '@/components/Workspace.vue'
import { demoSource } from '@/demo/source'

const source = demoSource()
</script>

<template>
  <div class="screen">
    <p class="banner small">This is a demo with an invented case. <router-link to="/app">Sign in</router-link> to use your own evidence.</p>
    <Workspace :source="source" base="/demo" demo />
  </div>
</template>

<style scoped>
.screen { height: 100dvh; display: grid; grid-template-rows: auto minmax(0, 1fr); }
.banner { padding: 0.5rem 1rem; text-align: center; background: var(--bg-raised); border-bottom: 1px solid var(--line); }
</style>
