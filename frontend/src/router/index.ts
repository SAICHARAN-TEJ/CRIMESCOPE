import { createMemoryHistory, createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { BRAND } from '@/brand'
import { DEMO_ID } from '@/demo/id'
import { pageAt, SITE_URL } from '@/site/pages'

const site: RouteRecordRaw[] = import.meta.env.VITE_SITE === 'off'
  ? [{ path: '/', redirect: '/app' }]
  : [{
      path: '/',
      component: () => import('@/site/SiteLayout.vue'),
      children: [
        { path: '', component: () => import('@/views/HomeView.vue') },
        { path: 'pricing', component: () => import('@/site/PricingView.vue') },
        { path: 'security', component: () => import('@/site/SecurityView.vue') },
        { path: 'law-firms', component: () => import('@/site/LawFirmsView.vue') },
        { path: 'investigators', component: () => import('@/site/InvestigatorsView.vue') },
        { path: 'insurance', component: () => import('@/site/InsuranceView.vue') },
        { path: 'install', component: () => import('@/site/InstallView.vue') },
        { path: 'test-results', component: () => import('@/site/ResultsView.vue') },
        { path: 'timeline-maker', component: () => import('@/site/TimelineView.vue') },
        { path: 'guides', component: () => import('@/site/GuidesView.vue') },
        { path: 'guides/ai-attorney-client-privilege', component: () => import('@/site/guides/PrivilegeGuide.vue') },
        { path: 'guides/prior-inconsistent-statement', component: () => import('@/site/guides/ImpeachmentGuide.vue') },
        { path: 'guides/compare-witness-statements', component: () => import('@/site/guides/StatementsGuide.vue') },
        { path: 'guides/case-chronology', component: () => import('@/site/guides/ChronologyGuide.vue') },
        { path: 'privacy', component: () => import('@/site/PrivacyView.vue') },
        { path: ':rest(.*)*', component: () => import('@/site/NotFoundView.vue') },
      ],
    }]

export function makeRouter() {
  const router = createRouter({
    history: import.meta.env.SSR ? createMemoryHistory() : createWebHistory(),
    scrollBehavior: (to, _from, saved) => saved ?? (to.hash ? { el: to.hash } : { top: 0 }),
    routes: [
      { path: '/app/:id?', component: () => import('@/views/AppView.vue'), meta: { title: 'Cases' } },
      { path: '/account', name: 'account', component: () => import('@/views/AppView.vue'), meta: { title: 'Your account' } },
      { path: '/activate', name: 'activate', component: () => import('@/views/AppView.vue'), meta: { title: 'Welcome' } },
      { path: '/team', name: 'team', component: () => import('@/views/AppView.vue'), meta: { title: 'People and plan' } },
      { path: '/demo', redirect: `/demo/${DEMO_ID}` },
      { path: '/demo/:id', component: () => import('@/views/DemoView.vue'), meta: { title: 'Demo case' } },
      ...site,
      ...(site.length && site[0].redirect ? [{ path: '/:rest(.*)*', redirect: '/app' }] : []),
    ],
  })
  // The first page has its head from the prerender step. This is for moving between pages.
  router.afterEach((to) => {
    if (import.meta.env.SSR) return
    const page = pageAt(to.path)
    document.title = page?.title ?? (to.meta.title ? `${to.meta.title} | ${BRAND}` : BRAND)
    if (!page) return
    document.querySelector('meta[name="description"]')?.setAttribute('content', page.description)
    document.querySelector('link[rel="canonical"]')?.setAttribute('href', SITE_URL + page.path)
  })
  return router
}
