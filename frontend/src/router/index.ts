import { createRouter, createWebHistory } from 'vue-router'

import AnnualPublicationView from '@/views/AnnualPublicationView.vue'
import Overview from '@/views/Overview.vue'
import PublicReportsView from '@/views/PublicReportsView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/public-reports', name: 'public-reports', component: PublicReportsView },
    { path: '/annual_summary/publication', name: 'annual-publication', component: AnnualPublicationView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
