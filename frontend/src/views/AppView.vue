<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { account, apiSource, resume } from '@/api'
import AccountDialog from '@/components/AccountDialog.vue'
import Icon from '@/components/Icon.vue'
import SignIn from '@/components/SignIn.vue'
import TeamView from '@/components/TeamView.vue'
import Workspace from '@/components/Workspace.vue'

const ready = ref(false)
const dialog = ref<InstanceType<typeof AccountDialog>>()
onMounted(async () => {
  if (!account.value) await resume()
  ready.value = true
})
</script>

<template>
  <template v-if="ready">
    <SignIn v-if="!account" />
    <div v-else class="screen">
      <Workspace :source="apiSource" base="/app">
        <template #account>
          <button type="button" class="btn account" @click="dialog?.open()"><Icon name="person" />{{ account.username }}</button>
        </template>
        <template v-if="$route.name === 'team'" #empty><TeamView /></template>
      </Workspace>
      <AccountDialog ref="dialog" />
    </div>
  </template>
</template>

<style scoped>
.screen { height: 100dvh; }
.account { width: 100%; justify-content: flex-start; background: none; }
</style>
