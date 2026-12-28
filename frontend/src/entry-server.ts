/** Only for scripts/prerender.mjs: draws a public page as HTML. */
import { createPinia } from 'pinia'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import App from './App.vue'
import { BRAND } from './brand'
import { makeRouter } from './router'
import { GUIDES, headOf, PAGES, SITE_URL } from './site/pages'

export { BRAND, GUIDES, PAGES, SITE_URL, headOf }

export async function render(path: string) {
  const router = makeRouter()
  const app = createSSRApp(App).use(createPinia()).use(router)
  await router.push(path)
  await router.isReady()
  const context: { modules?: Set<string> } = {}
  return { html: await renderToString(app, context), modules: [...(context.modules ?? [])] }
}
