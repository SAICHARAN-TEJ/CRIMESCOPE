<script setup lang="ts">
import type { Perspective } from '@/types'
defineProps<{ perspectives: Perspective[] }>()
</script>

<template>
  <p v-if="!perspectives.length" class="soft">No expert reviews were written for this case.</p>
  <ul v-else class="rows experts">
    <li v-for="p in perspectives" :key="p.persona_name">
      <h2>{{ p.persona_role }}</h2>
      <p class="prose">{{ p.insight }}</p>
      <details v-if="p.suspicions.length || p.alternative_interpretations.length || p.follow_up_questions.length">
        <summary>Points to check and other explanations</summary>
        <div class="more">
          <div v-if="p.suspicions.length"><h3>Points to check</h3><ul><li v-for="s in p.suspicions" :key="s">{{ s }}</li></ul></div>
          <div v-if="p.alternative_interpretations.length"><h3>Other explanations</h3><ul><li v-for="s in p.alternative_interpretations" :key="s">{{ s }}</li></ul></div>
          <div v-if="p.follow_up_questions.length"><h3>Questions to ask</h3><ul><li v-for="s in p.follow_up_questions" :key="s">{{ s }}</li></ul></div>
        </div>
      </details>
    </li>
  </ul>
  <p v-if="perspectives.length" class="small soft foot">These reviews are written by an AI taking each expert's point of view. They are not statements by real people.</p>
</template>

<style scoped>
.experts > li { display: grid; gap: 0.6rem; padding: 1.75rem 0; }
.experts > li:first-child { padding-top: 0; }
summary { width: fit-content; cursor: pointer; color: var(--blue); }
.more { display: grid; gap: 1.25rem; margin-top: 1rem; max-width: 68ch; }
.more ul { display: grid; gap: 0.35rem; margin-top: 0.25rem; }
.foot { margin-top: 1rem; }
</style>
