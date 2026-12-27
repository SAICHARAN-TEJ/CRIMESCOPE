import { createRouter, createWebHistory } from 'vue-router'
import { DEMO_ID } from '@/demo/id'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
  routes: [
    { path: '/', component: () => import('@/views/HomeView.vue') },
    { path: '/app/:id?', component: () => import('@/views/AppView.vue'), meta: { title: 'Cases' } },
    { path: '/demo', redirect: `/demo/${DEMO_ID}` },
    { path: '/demo/:id', component: () => import('@/views/DemoView.vue'), meta: { title: 'Demo case' } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} | CrimeScope` : 'CrimeScope'
})

export default router
