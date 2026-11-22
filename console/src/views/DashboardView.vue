<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import { api, type CaseStatus, type CaseSummary, errorMessage, type TestResult } from '@/api'
import StatusTag from '@/components/StatusTag.vue'
import { usePolling } from '@/composables/usePolling'
import { formatTime } from '@/format'
import { CASE_TYPE_LABELS } from '@/labels'

const router = useRouter()
const cases = ref<CaseSummary[] | null>(null)
const casesFailure = ref('')
const tests = ref<TestResult[] | null>(null)
const testsFailure = ref('')

/** 사례는 진행 중인 사례가 있거나 실패했을 때 5초마다 다시 읽는다. 테스트 결과와는 따로 읽는다. */
const { refresh } = usePolling(async (isLatest) => {
  try {
    const loaded = await api.listCases()
    if (!isLatest()) return false
    cases.value = loaded
    casesFailure.value = ''
    return loaded.some((item) => item.status === 'RUNNING')
  } catch (error) {
    if (!isLatest()) return false
    casesFailure.value = errorMessage(error)
    return true
  }
}, 5000)

async function loadTests() {
  try {
    tests.value = await api.listTestResults()
    testsFailure.value = ''
  } catch (error) {
    testsFailure.value = errorMessage(error)
  }
}

onMounted(() => {
  refresh()
  loadTests()
})

/** 담당자가 처리할 사례. 대시보드에서 가장 크게 보인다. */
const ACTION_TILES: Tile[] = [
  { label: '답변 대기', statuses: ['WAITING_INFO'] },
  { label: '검토 대기', statuses: ['WAITING_REVIEW'] },
]
const SUMMARY_TILES: Tile[] = [
  { label: '진행 중', statuses: ['RUNNING'] },
  { label: '완료', statuses: ['COMPLETED'] },
  { label: '보류', statuses: ['ON_HOLD', 'EMERGENCY_ONLY'] },
  { label: '오류', statuses: ['FAILED', 'STOPPED'] },
]

interface Tile {
  label: string
  statuses: CaseStatus[]
}

function withCounts(tiles: Tile[]) {
  return tiles.map((tile) => ({
    ...tile,
    count: cases.value ? cases.value.filter((item) => tile.statuses.includes(item.status)).length : null,
  }))
}

const actionTiles = computed(() => withCounts(ACTION_TILES))
const summaryTiles = computed(() => withCounts(SUMMARY_TILES))

const waiting = computed(() =>
  (cases.value ?? []).filter((item) => item.status === 'WAITING_REVIEW' || item.status === 'WAITING_INFO'),
)
const recent = computed(() => (cases.value ?? []).slice(0, 8))

const executedTests = computed(() => (tests.value ?? []).filter((test) => test.executed_at))
const matchedTests = computed(() => executedTests.value.filter((test) => test.matched))

function openCase(caseId: string) {
  router.push({ name: 'Case', params: { caseId } })
}
</script>

<template>
  <div class="page">
    <p v-if="casesFailure" class="notice notice-danger">{{ casesFailure }}</p>

    <div class="action-tiles">
      <RouterLink
        v-for="tile in actionTiles"
        :key="tile.label"
        :to="{ name: 'Cases', query: { status: tile.statuses.join(',') } }"
        class="panel tile action-tile"
        :class="{ 'has-items': tile.count }"
      >
        <span class="tile-label">{{ tile.label }}</span>
        <span class="tile-count">{{ tile.count ?? '-' }}</span>
      </RouterLink>
    </div>

    <div class="tiles">
      <RouterLink
        v-for="tile in summaryTiles"
        :key="tile.label"
        :to="{ name: 'Cases', query: { status: tile.statuses.join(',') } }"
        class="panel tile"
      >
        <span class="tile-label">{{ tile.label }}</span>
        <span class="tile-count">{{ tile.count ?? '-' }}</span>
      </RouterLink>
      <RouterLink :to="{ name: 'Cases' }" class="panel tile">
        <span class="tile-label">전체 사례</span>
        <span class="tile-count">{{ cases?.length ?? '-' }}</span>
      </RouterLink>
    </div>

    <div class="columns">
      <section class="panel">
        <header class="panel-head">대기 중인 사례</header>
        <div v-if="waiting.length" class="table-scroll">
          <table class="table">
            <thead>
              <tr>
                <th>상태</th>
                <th>긴급</th>
                <th>문의</th>
                <th>접수 시각</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in waiting"
                :key="item.case_id"
                class="is-clickable"
                tabindex="0"
                @click="openCase(item.case_id)"
                @keydown.enter="openCase(item.case_id)"
              >
                <td><StatusTag :status="item.status" /></td>
                <td><span v-if="item.is_urgent" class="tag tone-danger">긴급</span></td>
                <td class="cell-ellipsis">{{ item.input_text }}</td>
                <td class="cell-muted">{{ formatTime(item.created_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else-if="cases" class="panel-state">대기 중인 사례 없음</p>
        <p v-else class="panel-state">불러오는 중</p>
      </section>

      <section class="panel">
        <header class="panel-head">
          최근 사례
          <span class="spacer" />
          <RouterLink :to="{ name: 'NewCase' }" class="btn btn-fill new-case">새 문의</RouterLink>
        </header>
        <div v-if="recent.length" class="table-scroll">
          <table class="table">
            <thead>
              <tr>
                <th>접수 시각</th>
                <th>유형</th>
                <th>문의</th>
                <th>상태</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in recent"
                :key="item.case_id"
                class="is-clickable"
                tabindex="0"
                @click="openCase(item.case_id)"
                @keydown.enter="openCase(item.case_id)"
              >
                <td class="cell-muted">{{ formatTime(item.created_at) }}</td>
                <td>{{ item.case_type ? CASE_TYPE_LABELS[item.case_type] : '-' }}</td>
                <td class="cell-ellipsis">{{ item.input_text }}</td>
                <td><StatusTag :status="item.status" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="panel-state">{{ cases === null ? '불러오는 중' : '등록된 사례 없음' }}</p>
      </section>
    </div>

    <section class="panel">
      <header class="panel-head">시스템</header>
      <p v-if="testsFailure" class="panel-state is-failed">{{ testsFailure }}</p>
      <div v-else class="panel-body row">
        <RouterLink :to="{ name: 'TestResults' }">기대 결과 일치</RouterLink>
        <span v-if="tests" class="tag tone-accent">{{ matchedTests.length }} / {{ executedTests.length }}</span>
        <span v-else class="cell-muted">불러오는 중</span>
      </div>
    </section>
  </div>
</template>

<style scoped>
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: var(--gap);
}

.tile {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px var(--panel-padding);
  color: inherit;
  text-decoration: none;
}

.tile:hover {
  border-color: var(--accent);
}

.tile-label {
  color: var(--text-secondary);
}

.tile-count {
  font-size: 20px;
  font-weight: 700;
}

.action-tiles {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--gap);
}

.action-tile .tile-count {
  font-size: 30px;
}

.action-tile.has-items {
  border-left: 4px solid var(--tone-warn);
}

.action-tile.has-items .tile-count {
  color: var(--tone-warn);
}

.columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--gap);
  align-items: start;
}

@media (max-width: 1100px) {
  .columns {
    grid-template-columns: minmax(0, 1fr);
  }
}

.new-case {
  display: inline-flex;
  align-items: center;
  height: 28px;
  font-size: 12.5px;
  text-decoration: none;
}
</style>
