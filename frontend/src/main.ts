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
