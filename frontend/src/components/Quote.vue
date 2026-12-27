<script setup lang="ts">
/** Words from the evidence. Clicking opens the place they come from. */
// A missing boolean prop would count as false, and wrongly say "not found".
withDefaults(defineProps<{ quote: string; source?: string; found?: boolean }>(), { found: true })
defineEmits<{ show: [] }>()
</script>

<template>
  <button v-if="quote" type="button" class="quote" :disabled="found === false" @click="$emit('show')">
    <mark v-if="found !== false">{{ quote }}</mark>
    <span v-else class="soft">{{ quote }}</span>
    <small>
      <template v-if="found === false">These words were not found in the evidence</template>
      <template v-else>{{ (source || 'Show in evidence').replace(/^\[?Source:\s*|\]$/g, '') }}</template>
    </small>
  </button>
</template>
