<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Quote from './Quote.vue'
import type { CaseResult, Entity } from '@/types'

const props = defineProps<{ result: CaseResult }>()
const emit = defineEmits<{ show: [quote: string, source: string] }>()

const canvas = ref<HTMLElement>()
const selected = ref('')
let network: any
let theme: MediaQueryList | null = null

const byId = computed(() => new Map(props.result.entities.map((e) => [e.id, e])))
const entity = computed(() => byId.value.get(selected.value))
const words = (type: string) => type.replace(/_/g, ' ').toLowerCase()
const links = computed(() =>
  props.result.relationships
    .filter((r) => r.source_id === selected.value || r.target_id === selected.value)
    .map((r) => ({ ...r, from: byId.value.get(r.source_id)?.name, to: byId.value.get(r.target_id)?.name })),
)
const groups = computed(() => {
  const found = new Map<string, Entity[]>()
  for (const e of props.result.entities) found.set(e.type, [...(found.get(e.type) ?? []), e])
  return [...found].sort((a, b) => b[1].length - a[1].length)
})
const SUPPORT: Record<string, string> = {
  quoted: 'Backed by an exact quote',
  named: 'Named in the evidence, but the quote was not found',
  unverified: 'Not found word for word in the evidence',
}

/* Shape shows the kind, so the graph does not depend on colour. The headings below
   the graph carry the same shapes. */
const SHAPES: Record<string, [name: string, path: string]> = {
  Person: ['dot', 'M8 2a6 6 0 1 0 0 12A6 6 0 0 0 8 2Z'],
  Location: ['square', 'M3 3h10v10H3Z'],
  Event: ['diamond', 'M8 1l7 7-7 7-7-7Z'],
  Vehicle: ['triangle', 'M8 2l7 12H1Z'],
  Weapon: ['triangleDown', 'M8 14 1 2h14Z'],
  Organization: ['hexagon', 'M4.5 2h7L15 8l-3.5 6h-7L1 8Z'],
  Evidence: ['star', 'M8 1l2.1 4.700 5 .5-3.800 3.400 1.100 5L8 12l-4.400 2.600 1.100-5L.9 6.200l5-.5Z'],
}

function draw(vis: { Network: any }) {
  if (!canvas.value) return
  const css = getComputedStyle(document.documentElement)
  const v = (name: string) => css.getPropertyValue(name).trim()
  network?.destroy()
  network = new vis.Network(
    canvas.value,
    {
      nodes: props.result.entities.map((e) => ({ id: e.id, label: e.name, shape: SHAPES[e.type]?.[0] ?? 'dot', size: e.type === 'Person' ? 17 : 12 })),
      edges: props.result.relationships.map((r, i) => ({ id: i, from: r.source_id, to: r.target_id, label: words(r.type) })),
    },
    {
      autoResize: true,
      nodes: {
        color: { background: v('--ink-2'), border: v('--ink-2'), highlight: { background: v('--blue-fill'), border: v('--blue-fill') } },
        font: { color: v('--ink'), size: 16, face: 'system-ui', strokeWidth: 4, strokeColor: v('--bg-soft') },
      },
      edges: {
        color: { color: v('--ink-2'), opacity: 0.45, highlight: v('--blue') }, arrows: { to: { scaleFactor: 0.5 } }, smooth: { enabled: true, type: 'continuous', roundness: 0.3 },
        font: { color: v('--ink-2'), size: 13, strokeWidth: 4, strokeColor: v('--bg-soft'), align: 'middle' },
      },
      physics: { barnesHut: { gravitationalConstant: -5200, springLength: 150, avoidOverlap: 0.4 }, stabilization: { iterations: 250 } },
      layout: { randomSeed: 7 },
      interaction: { zoomView: false, keyboard: false },
    },
  )
  network.once('stabilizationIterationsDone', () => network?.setOptions({ physics: false }))
  network.on('selectNode', (e: any) => (selected.value = e.nodes[0]))
  network.on('deselectNode', () => (selected.value = ''))
}

onMounted(async () => {
  if (!props.result.entities.length) return
  const vis = await import('vis-network')
  draw(vis)
  theme = matchMedia('(prefers-color-scheme: dark)')
  theme.onchange = () => draw(vis)
})
watch(selected, (id) => {
  if (network && id && network.getSelectedNodes()[0] !== id) {
    network.selectNodes([id])
    network.focus(id, { scale: 1, animation: !matchMedia('(prefers-reduced-motion: reduce)').matches })
  }
})
onBeforeUnmount(() => {
  if (theme) theme.onchange = null
  network?.destroy()
})
</script>

<template>
  <p v-if="!result.entities.length" class="soft">No people, places or events were found in this case.</p>
  <div v-else class="connections">
    <div ref="canvas" class="canvas" role="img" :aria-label="`Graph of ${result.entities.length} entities and ${result.relationships.length} links. The same information is in the list below.`" />

    <section v-if="entity" class="detail" aria-live="polite">
      <h2>{{ entity.name }}</h2>
      <p class="soft">{{ entity.type }}<template v-if="entity.properties?.role">, {{ entity.properties.role }}</template></p>
      <p v-if="entity.properties?.description" class="prose">{{ entity.properties.description }}</p>
      <Quote v-if="entity.quote" :quote="entity.quote" :source="entity.source" :found="entity.verification === 'quoted'"
        @show="emit('show', entity.quote!, entity.source ?? '')" />
      <p class="small soft">{{ SUPPORT[entity.verification ?? 'unverified'] }}<template v-if="entity.votes">. Found by {{ entity.votes }} independent readers</template>.</p>
      <ul v-if="links.length" class="rows links">
        <li v-for="(l, i) in links" :key="i">
          <p>{{ l.from }} <span class="soft">{{ words(l.type) }}</span> {{ l.to }}</p>
          <Quote v-if="l.quote" :quote="l.quote" :source="l.source" :found="l.verification === 'quoted'" @show="emit('show', l.quote!, l.source ?? '')" />
        </li>
      </ul>
    </section>

    <section class="groups">
      <div v-for="[type, items] in groups" :key="type">
        <h3><svg v-if="SHAPES[type]" width="13" height="13" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path :d="SHAPES[type][1]" /></svg>{{ type }}</h3>
        <ul><li v-for="e in items" :key="e.id"><button type="button" :aria-pressed="e.id === selected" @click="selected = e.id">{{ e.name }}</button></li></ul>
      </div>
    </section>
  </div>
</template>

<style scoped>
.connections { display: grid; gap: 2rem; }
.canvas { height: min(30rem, 70dvh); border-radius: var(--r-l); background: var(--bg-soft); overflow: hidden; }
.detail { display: grid; gap: 0.6rem; }
.links { margin-top: 1rem; }
.links li { padding: 0.8rem 0; }
.groups { display: grid; grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr)); gap: 1.75rem; }
.groups h3 { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.4rem; }
.groups svg { color: var(--ink-2); }
.groups button { border: 0; background: none; padding: 0.3rem 0; text-align: left; color: var(--blue); }
.groups button:hover { text-decoration: underline; text-underline-offset: 0.18em; }
.groups button[aria-pressed="true"] { color: var(--ink); font-weight: 600; }
</style>
