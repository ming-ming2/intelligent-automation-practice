<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

interface NavItem {
  name: string
  label: string
  /** 이 화면에 있을 때도 메뉴를 고른 상태로 둔다(상세 화면 등). */
  alsoActiveOn?: string[]
}

const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: '업무',
    items: [
      { name: 'Dashboard', label: '대시보드' },
      { name: 'Cases', label: '사례', alsoActiveOn: ['Case', 'RetrievalSpace'] },
      { name: 'NewCase', label: '새 문의' },
      { name: 'Regions', label: '공개 실종정보 현황' },
    ],
  },
  {
    group: '시스템',
    items: [
      { name: 'TestResults', label: '테스트 결과' },
      { name: 'Graph', label: '처리 흐름' },
      { name: 'Documents', label: '근거 문서', alsoActiveOn: ['EmbeddingSpace'] },
    ],
  },
]

const route = useRoute()
const router = useRouter()

const crumbs = computed(() => {
  const items: { label: string; to?: { name: string } }[] = []
  if (route.meta.parent) {
    items.push({ label: router.resolve({ name: route.meta.parent }).meta.title ?? '', to: { name: route.meta.parent } })
  }
  if (route.meta.title) items.push({ label: route.meta.title })
  if (route.params.caseId) items.push({ label: String(route.params.caseId) })
  return items
})

function isActive(item: NavItem): boolean {
  const name = String(route.name)
  return name === item.name || (item.alsoActiveOn ?? []).includes(name)
}
</script>

<template>
  <div class="layout">
    <header class="topbar">
      <RouterLink :to="{ name: 'Dashboard' }" class="brand">SafeFind <span class="brand-ai">AI</span></RouterLink>
    </header>
    <div class="crumbbar">
      <h1 class="crumbs">
        <template v-for="(crumb, index) in crumbs" :key="index">
          <span v-if="index > 0" class="crumb-sep">›</span>
          <RouterLink v-if="crumb.to" :to="crumb.to" class="crumb-link">{{ crumb.label }}</RouterLink>
          <span v-else class="crumb-leaf">{{ crumb.label }}</span>
        </template>
      </h1>
    </div>
    <div class="shell">
      <nav class="sidebar">
        <section v-for="section in NAV" :key="section.group" class="nav-section">
          <div class="nav-group">{{ section.group }}</div>
          <RouterLink
            v-for="item in section.items"
            :key="item.name"
            :to="{ name: item.name }"
            class="nav-item"
            :class="{ 'is-active': isActive(item) }"
          >
            {{ item.label }}
          </RouterLink>
        </section>
      </nav>
      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>

<style scoped>
.layout {
  display: flex;
  flex-direction: column;
  height: 100vh;
}

.topbar {
  display: flex;
  align-items: center;
  flex: 0 0 56px;
  padding: 0 18px;
  color: var(--topbar-ink);
  background: var(--topbar-bg);
  box-shadow: inset 0 2px var(--accent-fill);
}

.brand {
  color: #f2f5f4;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.01em;
  text-decoration: none;
}

.brand-ai {
  color: var(--accent-fill);
}

.crumbbar {
  display: flex;
  align-items: center;
  flex: 0 0 44px;
  padding: 0 var(--page-gutter-x);
  background: var(--bg-secondary);
  border-bottom: 1px solid var(--border-color);
}

.crumbs {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0;
  font-size: 13.5px;
  font-weight: 500;
}

.crumb-sep,
.crumb-link {
  color: var(--text-muted);
}

.crumb-link {
  text-decoration: none;
}

.crumb-link:hover {
  color: var(--accent);
}

.shell {
  display: flex;
  flex: 1;
  min-height: 0;
}

.sidebar {
  flex: 0 0 200px;
  overflow-y: auto;
  background: var(--bg-card);
  border-right: 1px solid var(--border-color);
}

.nav-section {
  padding: 6px 0 10px;
  border-bottom: 1px solid var(--border-soft);
}

.nav-group {
  padding: 8px 16px 4px;
  color: var(--text-muted);
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.nav-item {
  display: block;
  padding: 9px 16px;
  color: var(--text-primary);
  font-size: 14px;
  text-decoration: none;
}

.nav-item:hover {
  background: var(--hover-soft);
}

.nav-item.is-active {
  background: var(--accent-fill);
  font-weight: 700;
}

.content {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  background: var(--bg-secondary);
}
</style>
