<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { account, apiSource, confirming, resume } from '@/api'
import AccountView from '@/components/AccountView.vue'
import Icon from '@/components/Icon.vue'
import SignIn from '@/components/SignIn.vue'
import TeamView from '@/components/TeamView.vue'
import Workspace from '@/components/Workspace.vue'

const route = useRoute()
const router = useRouter()
const ready = ref(false)
const dialog = ref<HTMLDialogElement>()
// The code is behind the #, so it is never sent to a server or written to a log.
const activation = route.name === 'activate' ? route.hash.slice(1) : ''

onMounted(async () => {
  if (activation) await router.replace({ hash: '' })
  else if (!account.value) await resume()
  ready.value = true
})
watch(confirming, (now) => { if (now) dialog.value?.showModal(); else dialog.value?.close() })
const entered = () => { if (route.name === 'activate') void router.push('/app') }
</script>

<template>
  <template v-if="ready">
    <SignIn v-if="!account" :activation="activation || undefined" @done="entered" />
    <div v-else class="screen">
      <Workspace :source="apiSource" base="/app">
        <template #account>
          <router-link to="/account" class="btn account"><Icon name="person" />{{ account.username }}</router-link>
        </template>
        <template v-if="route.name === 'team' || route.name === 'account'" #empty>
          <TeamView v-if="route.name === 'team'" />
          <AccountView v-else />
        </template>
      </Workspace>
    </div>
    <dialog ref="dialog" aria-label="Confirm it is you" @cancel="confirming?.cancel()">
      <template v-if="confirming">
        <SignIn :again="account?.username" @done="confirming.done()" />
        <button type="button" class="btn plain" @click="confirming.cancel()">Cancel</button>
      </template>
    </dialog>
  </template>
</template>

<style scoped>
.screen { height: 100dvh; }
.account { width: 100%; justify-content: flex-start; background: none; }
</style>
