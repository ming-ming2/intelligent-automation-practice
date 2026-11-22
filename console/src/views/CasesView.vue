<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { api, type CaseStatus, type CaseSummary, errorMessage } from '@/api'
import StatusTag from '@/components/StatusTag.vue'
import { usePolling } from '@/composables/usePolling'
import { formatTime } from '@/format'
import { CASE_TYPE_LABELS, STATUS_LABELS } from '@/labels'

const route = useRoute()
const router = useRouter()
const cases = ref<CaseSummary[] | null>(null)
const failure = ref('')

/** 진행 중인 사례가 있거나 조회에 실패하면 5초 뒤 다시 읽는다. */
const { refresh } = usePolling(async (isLatest) => {
  try {
    const loaded = await api.listCases()
    if (!isLatest()) return false
    cases.value = loaded
    failure.value = ''
    return loaded.some((item) => item.status === 'RUNNING')
  } catch (error) {
    if (!isLatest()) return false
    failure.value = errorMessage(error)
    return true
  }
}, 5000)

onMounted(refresh)

/** 주소의 ?status=A,B 로 거른다. 대시보드의 숫자를 누르면 이 주소로 온다. */
const statusFilter = computed(() => {
  const value = route.query.status
  return typeof value === 'string' && value ? (value.split(',') as CaseStatus[]) : []
})

const shown = computed(() =>
  (cases.value ?? []).filter((item) => !statusFilter.value.length || statusFilter.value.includes(item.status)),
)

const FILTERS = Object.keys(STATUS_LABELS) as CaseStatus[]

function setFilter(status: CaseStatus | null) {
  router.replace({ query: status ? { status } : {} })
}

function openCase(caseId: string) {
  router.push({ name: 'Case', params: { caseId } })
}
</script>

<template>
  <div class="page">
    <section class="panel">
      <header class="panel-head">
        <button type="button" class="chip" :class="{ 'is-on': !statusFilter.length }" @click="setFilter(null)">
          전체
        </button>
        <button
          v-for="status in FILTERS"
          :key="status"
          type="button"
          class="chip"
          :class="{ 'is-on': statusFilter.length === 1 && statusFilter[0] === status }"
          @click="setFilter(status)"
        >
          {{ STATUS_LABELS[status] }}
        </button>
        <span class="spacer" />
        <RouterLink :to="{ name: 'NewCase' }" class="btn btn-fill new-case">새 문의</RouterLink>
      </header>
      <div v-if="shown.length" class="table-scroll">
        <table class="table">
          <thead>
            <tr>
              <th>접수 시각</th>
              <th>사례 ID</th>
              <th>유형</th>
              <th>문의</th>
              <th>긴급</th>
              <th>상태</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in shown"
              :key="item.case_id"
              class="is-clickable"
              tabindex="0"
              @click="openCase(item.case_id)"
              @keydown.enter="openCase(item.case_id)"
            >
              <td class="cell-muted">{{ formatTime(item.created_at) }}</td>
              <td class="mono">{{ item.case_id }}</td>
              <td>{{ item.case_type ? CASE_TYPE_LABELS[item.case_type] : '-' }}</td>
              <td class="cell-ellipsis">{{ item.input_text }}</td>
              <td><span v-if="item.is_urgent" class="tag tone-danger">긴급</span></td>
              <td><StatusTag :status="item.status" /></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else-if="failure" class="panel-state is-failed">{{ failure }}</p>
      <p v-else class="panel-state">{{ cases === null ? '불러오는 중' : statusFilter.length ? '조건에 맞는 사례 없음' : '등록된 사례 없음' }}</p>
    </section>
  </div>
</template>

<style scoped>
.panel-head {
  flex-wrap: wrap;
  font-weight: 500;
}

.new-case {
  display: inline-flex;
  align-items: center;
  height: 28px;
  font-size: 12.5px;
  text-decoration: none;
}
</style>
