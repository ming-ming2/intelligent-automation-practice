<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { api, errorMessage, type TestResult } from '@/api'
import { formatTime } from '@/format'
import { API_STATUS_LABELS, nodeLabel, statusLabel } from '@/labels'

const results = ref<TestResult[] | null>(null)
const failure = ref('')
const openedId = ref<string | null>(null)

async function load() {
  failure.value = ''
  try {
    results.value = await api.listTestResults()
  } catch (error) {
    failure.value = errorMessage(error)
  }
}

onMounted(load)

const executed = computed(() => (results.value ?? []).filter((result) => result.executed_at))
const matched = computed(() => executed.value.filter((result) => result.matched))

function toggle(id: string) {
  openedId.value = openedId.value === id ? null : id
}
</script>

<template>
  <div class="page">
    <section class="panel">
      <header class="panel-head">
        테스트 시나리오
        <span class="spacer" />
        <span v-if="results" class="tag tone-accent">기대 결과 일치 {{ matched.length }} / {{ executed.length }}</span>
      </header>
      <div v-if="results?.length" class="table-scroll">
        <table class="table">
          <thead>
            <tr>
              <th>ID</th>
              <th>시나리오</th>
              <th>실행 시각</th>
              <th>실행 상태</th>
              <th>공개 API</th>
              <th>기대 결과와 비교</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="result in results" :key="result.id">
              <tr
                class="is-clickable"
                tabindex="0"
                :aria-expanded="openedId === result.id"
                @click="toggle(result.id)"
                @keydown.enter="toggle(result.id)"
              >
                <td class="mono">{{ result.id }}</td>
                <td>{{ result.title }}</td>
                <td class="cell-muted">{{ formatTime(result.executed_at) }}</td>
                <td>{{ statusLabel(result.status) }}</td>
                <td>{{ result.api_status ? API_STATUS_LABELS[result.api_status] : '-' }}</td>
                <td>
                  <span v-if="result.read_error" class="tag tone-danger">결과 파일 읽기 실패</span>
                  <span v-else-if="result.matched === undefined" class="tag">미실행</span>
                  <span v-else class="tag" :class="result.matched ? 'tone-ok' : 'tone-danger'">
                    {{ result.matched ? '일치' : '불일치' }}
                  </span>
                </td>
              </tr>
              <tr v-if="openedId === result.id" class="detail-row">
                <td colspan="6">
                  <dl class="facts">
                    <dt>문의</dt>
                    <dd>{{ result.input }}</dd>
                    <dt>기대 경로</dt>
                    <dd>
                      <span v-for="(node, index) in result.expected_nodes" :key="index" class="chip is-on">
                        {{ nodeLabel(node) }}
                      </span>
                    </dd>
                    <dt>실행 경로</dt>
                    <dd>
                      <span
                        v-for="(node, index) in result.path ?? []"
                        :key="index"
                        class="chip"
                        :class="{ 'is-on': result.expected_nodes.includes(node) }"
                      >
                        {{ nodeLabel(node) }}
                      </span>
                    </dd>
                    <template v-if="result.result_file">
                      <dt>결과 파일</dt>
                      <dd class="mono">results/{{ result.result_file }}</dd>
                    </template>
                  </dl>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-else-if="failure" class="panel-state is-failed row">
        {{ failure }}
        <button type="button" class="btn" @click="load">다시 불러오기</button>
      </div>
      <p v-else class="panel-state">{{ results === null ? '불러오는 중' : '등록된 테스트 시나리오 없음' }}</p>
    </section>
  </div>
</template>

<style scoped>
.detail-row td {
  background: var(--bg-secondary);
}
</style>
