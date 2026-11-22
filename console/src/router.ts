import { createRouter, createWebHistory } from 'vue-router'

import CasesView from './views/CasesView.vue'
import CaseView from './views/CaseView.vue'
import DashboardView from './views/DashboardView.vue'
import DocumentsView from './views/DocumentsView.vue'
import GraphView from './views/GraphView.vue'
import NewCaseView from './views/NewCaseView.vue'
import TestResultsView from './views/TestResultsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'Dashboard', component: DashboardView, meta: { title: '대시보드' } },
    { path: '/cases', name: 'Cases', component: CasesView, meta: { title: '사례' } },
    { path: '/cases/new', name: 'NewCase', component: NewCaseView, meta: { title: '새 문의' } },
    { path: '/cases/:caseId', name: 'Case', component: CaseView, props: true, meta: { parent: 'Cases' } },
    { path: '/cases/:caseId/space', name: 'RetrievalSpace', component: () => import('./views/RetrievalSpaceView.vue'), props: true, meta: { title: '검색 근거', parent: 'Cases' } },
    { path: '/tests', name: 'TestResults', component: TestResultsView, meta: { title: '테스트 결과' } },
    { path: '/graph', name: 'Graph', component: GraphView, meta: { title: '처리 흐름' } },
    { path: '/documents', name: 'Documents', component: DocumentsView, meta: { title: '근거 문서' } },
    { path: '/documents/space', name: 'EmbeddingSpace', component: () => import('./views/RetrievalSpaceView.vue'), meta: { title: '문서 분포', parent: 'Documents' } },
    { path: '/public-regions', name: 'Regions', component: () => import('./views/RegionsView.vue'), meta: { title: '공개 실종정보 현황' } },
    { path: '/:pathMatch(.*)*', redirect: { name: 'Dashboard' } },
  ],
})
