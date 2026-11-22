<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api, errorMessage, type TestResult } from '@/api'

const router = useRouter()
const text = ref('')
const scenarios = ref<TestResult[]>([])
const sending = ref(false)
const failure = ref('')

onMounted(async () => {
  try {
    scenarios.value = await api.listTestResults()
  } catch {
    // 시나리오 목록은 입력을 돕는 것이라, 못 불러와도 문의는 쓸 수 있다.
  }
})

/** 작성 중인 문의가 있으면 바꾸기 전에 확인한다. 취소하면 선택을 되돌린다. */
function useScenario(event: Event) {
  const select = event.target as HTMLSelectElement
  const scenario = scenarios.value.find((item) => item.id === select.value)
  if (!scenario) return
  if (text.value.trim() && text.value !== scenario.input && !window.confirm('작성 중인 문의를 선택한 시나리오의 예시로 바꾸시겠습니까?')) {
    select.value = ''
    return
  }
  text.value = scenario.input
}

async function submit() {
  sending.value = true
  failure.value = ''
  try {
    const { case_id } = await api.createCase(text.value)
    router.push({ name: 'Case', params: { caseId: case_id } })
  } catch (error) {
    failure.value = errorMessage(error)
    sending.value = false
  }
}
</script>

<template>
  <div class="page">
    <section class="panel">
      <header class="panel-head">
        문의
        <span class="spacer" />
        <select v-if="scenarios.length" class="field scenario" aria-label="테스트 시나리오" :disabled="sending" @change="useScenario">
          <option value="">테스트 시나리오</option>
          <option v-for="scenario in scenarios" :key="scenario.id" :value="scenario.id">
            {{ scenario.id }} {{ scenario.title }}
          </option>
        </select>
      </header>
      <div class="panel-body">
        <textarea v-model="text" class="field inquiry" maxlength="2000" aria-label="문의" :disabled="sending" />
        <div class="row actions">
          <span class="cell-muted">{{ text.length }} / 2000</span>
          <span class="spacer" />
          <button type="button" class="btn btn-fill" :disabled="sending || !text.trim()" @click="submit">
            {{ sending ? '접수 중' : '분석 시작' }}
          </button>
        </div>
      </div>
      <p v-if="failure" class="panel-state is-failed">{{ failure }}</p>
    </section>
  </div>
</template>

<style scoped>
.scenario {
  width: auto;
  max-width: 340px;
  padding: 4px 8px;
  font-weight: 400;
}

.inquiry {
  min-height: 180px;
}

.actions {
  margin-top: 10px;
}
</style>
