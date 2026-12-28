<template>
  <section class="claim">
    <div class="say"><slot /></div>
    <aside v-if="$slots.proof" class="proof" aria-label="How to check this"><slot name="proof" /></aside>
  </section>
</template>
