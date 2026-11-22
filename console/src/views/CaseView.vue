<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { api, type CaseDetail, type CaseStatus, errorMessage, type GraphStructure } from '@/api'
import CaseActions from '@/components/CaseActions.vue'
import CaseReport from '@/components/CaseReport.vue'
import FlowGraph from '@/components/FlowGraph.vue'
import PublicApiResult from '@/components/PublicApiResult.vue'
import StatusTag from '@/components/StatusTag.vue'
import { usePolling } from '@/composables/usePolling'
import { activeArticles, emergencyNotice, formatTime } from '@/format'
import {
  API_STATUS_LABELS,
  CASE_TYPE_LABELS,
  citationName,
  FACT_LABELS,
  nodeLabel,
  traceSummary,
  TERMINAL_STATUSES,
} from '@/labels'

const props = defineProps<{ caseId: string }>()

const detail = ref<CaseDetail | null>(null)
const failure = ref('')
const graph = ref<GraphStructure | null>(null)
const graphFailure = ref('')

/** 실행 중에는 2초마다 다시 읽는다. 조회에 실패해도 같은 간격으로 다시 시도한다. */
const { refresh } = usePolling(async (isLatest) => {
  try {
    const loaded = await api.getCase(props.caseId)
    if (!isLatest()) return false
    detail.value = loaded
    failure.value = ''
    return loaded.status === 'RUNNING'
  } catch (error) {
    if (!isLatest()) return false
    failure.value = errorMessage(error)
    return true
  }
}, 2000)

watch(
  () => props.caseId,
  () => {
    detail.value = null
    failure.value = ''
    refresh()
  },
  { immediate: true },
)

async function loadGraph() {
  graphFailure.value = ''
  try {
    graph.value = await api.getGraph()
  } catch (error) {
    graphFailure.value = errorMessage(error)
  }
}

onMounted(loadGraph)

const state = computed(() => detail.value?.state)
const finished = computed(() => !!detail.value && TERMINAL_STATUSES.has(detail.value.status))

const path = computed(() => {
  const nodes = (state.value?.execution_trace ?? []).map((entry) => entry.node)
  return finished.value ? [...nodes, '__end__'] : nodes
})

const current = computed(() => (finished.value ? null : (detail.value?.next[0] ?? null)))

/** 현재 Node에 붙이는 꼬리표. 실패·중단된 사례의 Node를 「진행 중」으로 보이지 않는다. */
const currentTag = computed(() => {
  if (!detail.value) return null
  if (detail.value.waiting) return { label: '대기', tone: 'tone-warn' }
  if (detail.value.status === 'RUNNING') return { label: '진행 중', tone: 'tone-info' }
  if (detail.value.status === 'FAILED') return { label: '실패 위치', tone: 'tone-danger' }
  return { label: '중단 위치', tone: '' }
})

/**
 * 결과가 나온 사례(검토 대기·종료)는 보고서와 검토 입력을 먼저, 실행 중이거나 실패·중단된 사례는
 * 실행 경로를 먼저 보인다.
 */
const RESULT_FIRST = new Set<CaseStatus>(['WAITING_REVIEW', ...TERMINAL_STATUSES])
const resultFirst = computed(() => !!detail.value && RESULT_FIRST.has(detail.value.status))
const parts = computed(() => (resultFirst.value ? ['result', 'process'] : ['process', 'result']))

const report = computed(() => state.value?.final_report ?? state.value?.draft_report ?? null)

const facts = computed(
  () => Object.entries(state.value?.case_facts ?? {}).filter(([, value]) => value) as [string, string][],
)

const docsById = computed(() => new Map((state.value?.retrieved_docs ?? []).map((doc) => [doc.chunk_id, doc])))

/** 근거 판단의 칩 이름. 보고서의 근거 칩과 같은 형식이다. */
function evidenceName(chunkId: string): string {
  const doc = docsById.value.get(chunkId)
  return doc ? citationName(doc) : chunkId
}

const relevantIds = computed(() => new Set(state.value?.evidence_assessment?.relevant_chunk_ids ?? []))
</script>

<template>
  <div class="page">
    <p v-if="failure" class="notice notice-danger">{{ failure }}</p>
    <p v-if="!detail && !failure" class="panel-state">불러오는 중</p>

    <template v-if="detail && state">
      <section class="panel">
        <header class="panel-head case-head">
          <span class="mono">{{ detail.case_id }}</span>
          <StatusTag :status="detail.status" />
          <span v-if="detail.case_type" class="tag">{{ CASE_TYPE_LABELS[detail.case_type] }}</span>
          <span v-if="detail.is_urgent" class="tag tone-danger">긴급</span>
          <span class="spacer" />
          <span class="cell-muted">{{ formatTime(detail.created_at) }}</span>
        </header>
        <div class="panel-body summary">
          <p class="inquiry">{{ detail.input_text }}</p>
          <dl v-if="facts.length || state.clarification_answers?.length || state.api_status" class="facts">
            <template v-for="[key, value] in facts" :key="key">
              <dt>{{ FACT_LABELS[key] ?? key }}</dt>
              <dd>{{ value }}</dd>
            </template>
            <template v-for="(answer, index) in state.clarification_answers ?? []" :key="`answer-${index}`">
              <dt>추가 답변 {{ index + 1 }}</dt>
              <dd>{{ answer }}</dd>
            </template>
            <template v-if="state.api_status">
              <dt>공개 API</dt>
              <dd>{{ API_STATUS_LABELS[state.api_status] }}</dd>
            </template>
          </dl>
        </div>
      </section>

      <!-- 보고서가 바로 아래에 오고 긴급 안내를 담고 있으면 같은 안내를 두 번 보이지 않는다. -->
      <p v-if="state.emergency_notice && !(resultFirst && report?.emergency.provided)" class="notice notice-danger">
        {{ emergencyNotice(state.emergency_notice) }}
      </p>
      <p v-if="state.hold_reason" class="notice notice-warn">{{ state.hold_reason }}</p>
      <p v-if="detail.error" class="notice notice-danger mono">{{ detail.error }}</p>

      <CaseActions
        v-if="detail.waiting?.kind === 'clarification'"
        :key="detail.waiting.id"
        :case-id="detail.case_id"
        :waiting="detail.waiting"
        @submitted="refresh"
      />

      <template v-for="part in parts" :key="part">
        <div v-if="part === 'process'" class="flow-row">
          <section class="panel">
            <header class="panel-head">실행 경로</header>
            <FlowGraph v-if="graph" :graph="graph" :path="path" :current="current" />
            <div v-else-if="graphFailure" class="panel-state is-failed row">
              {{ graphFailure }}
              <button type="button" class="btn" @click="loadGraph">다시 불러오기</button>
            </div>
            <p v-else class="panel-state">불러오는 중</p>
          </section>
          <section class="panel trace-panel">
            <header class="panel-head">실행 기록</header>
            <ol class="trace">
              <li v-for="(entry, index) in state.execution_trace" :key="index">
                <div class="row">
                  <span class="trace-node">{{ nodeLabel(entry.node) }}</span>
                  <span class="spacer" />
                  <span class="cell-muted">{{ formatTime(entry.at).slice(11) }}</span>
                </div>
                <div class="trace-summary">{{ traceSummary(entry.summary) }}</div>
              </li>
              <li v-if="current && currentTag" class="is-current">
                <div class="row">
                  <span class="trace-node">{{ nodeLabel(current) }}</span>
                  <span class="spacer" />
                  <span class="tag" :class="currentTag.tone">{{ currentTag.label }}</span>
                </div>
              </li>
            </ol>
          </section>
        </div>

        <template v-else>
          <CaseReport
            v-if="report"
            :report="report"
            :final="!!state.final_report"
            :docs="state.retrieved_docs"
            :validation-history="state.validation_history"
            :review-history="state.review_history"
          />
          <section v-else-if="detail.public_api" class="panel">
            <header class="panel-head">공개 API 조회</header>
            <div class="panel-body">
              <PublicApiResult :section="detail.public_api" />
            </div>
          </section>
          <!-- 보고서를 다 읽은 자리에서 바로 결정하도록 검토 입력은 보고서 아래에 둔다. -->
          <CaseActions
            v-if="detail.waiting?.kind === 'review'"
            :key="detail.waiting.id"
            :case-id="detail.case_id"
            :waiting="detail.waiting"
            @submitted="refresh"
          />
        </template>
      </template>

      <section v-if="state.evidence_assessment" class="panel">
        <header class="panel-head">
          근거 판단
          <span class="spacer" />
          <RouterLink class="btn" :to="{ name: 'RetrievalSpace', params: { caseId: detail.case_id } }">검색 근거</RouterLink>
        </header>
        <div class="panel-body">
          <dl class="facts">
            <template v-for="(chunkIds, topic) in state.evidence_assessment.covered" :key="topic">
              <dt>{{ topic }}</dt>
              <dd>
                <span v-for="chunkId in chunkIds" :key="chunkId" class="chip" :title="chunkId">
                  {{ evidenceName(chunkId) }}
                </span>
                <span v-if="!chunkIds.length" class="tag tone-warn">미확보</span>
              </dd>
            </template>
          </dl>
        </div>
        <div class="table-scroll">
          <table class="table">
            <thead>
              <tr>
                <th>발췌문 ID</th>
                <th>문서</th>
                <th>조문</th>
                <th>유사도</th>
                <th>채택 여부</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="doc in state.retrieved_docs" :key="doc.chunk_id">
                <td class="mono">{{ doc.chunk_id }}</td>
                <td>{{ doc.title }}</td>
                <td class="cell-muted">{{ activeArticles(doc.section) || '-' }}</td>
                <td>{{ doc.score.toFixed(3) }}</td>
                <td><span v-if="relevantIds.has(doc.chunk_id)" class="tag tone-accent">채택</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.case-head {
  flex-wrap: wrap;
}

.summary {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.inquiry {
  margin: 0;
  font-size: 14px;
  overflow-wrap: anywhere;
}

.flow-row {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(280px, 2fr);
  gap: var(--gap);
}

/* 실행 기록은 실행 경로 그래프와 높이를 맞추고, 넘치는 기록은 안에서 스크롤한다. */
.trace-panel {
  display: flex;
  flex-direction: column;
  contain: size;
}

@media (max-width: 1200px) {
  .flow-row {
    grid-template-columns: minmax(0, 1fr);
  }

  .trace-panel {
    contain: none;
    max-height: 480px;
  }
}

.trace {
  flex: 1;
  min-height: 0;
  margin: 0;
  padding: 6px 0;
  overflow-y: auto;
  list-style: none;
}

.trace li {
  padding: 7px var(--panel-padding);
  border-bottom: 1px solid var(--border-soft);
}

.trace li.is-current {
  background: var(--pick-soft);
}

.trace-node {
  font-weight: 700;
}

.trace-summary {
  color: var(--text-secondary);
  font-size: 12.5px;
  overflow-wrap: anywhere;
}
</style>
