import { createApp, createSSRApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { makeRouter } from './router'
import './styles/app.css'

const root = document.querySelector('#app')!
const router = makeRouter()
// Prerendered pages already have content, which is taken over instead of drawn again.
const app = (root.childElementCount ? createSSRApp : createApp)(App).use(createPinia()).use(router)
router.isReady().then(() => app.mount(root))

// No tracking. If somebody came from an ad and then writes to us, the e-mail names the ad.
const ad = new URLSearchParams(location.search).get('utm_campaign')?.replace(/[^\w-]/g, '').slice(0, 60)
if (ad) {
  document.addEventListener('click', (e) => {
    const link = (e.target as Element).closest?.('a[href^="mailto:"]') as HTMLAnchorElement | null
    if (link && !link.href.includes('body=')) link.href += `&body=${encodeURIComponent(`\n\n(Found through: ${ad})`)}`
  })
}
