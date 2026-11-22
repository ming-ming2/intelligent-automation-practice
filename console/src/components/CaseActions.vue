<script setup lang="ts">
import { computed, ref } from 'vue'

import { api, errorMessage, type ReviewDecision, type Waiting } from '@/api'

const props = defineProps<{ caseId: string; waiting: Waiting }>()
const emit = defineEmits<{ submitted: [] }>()

const text = ref('')
/** 제출 중인 동작을 기록해 해당 버튼에 진행 상태를 표시한다. */
const pending = ref<string | null>(null)
const sending = computed(() => pending.value !== null)
const failure = ref('')

/**
 * 제출에 성공하면 사례 상태가 갱신될 때까지 버튼을 비활성화한다.
 * 새 대기 상태에는 별도의 waiting.id를 사용한다.
 */
async function send(name: string, action: () => Promise<unknown>) {
  pending.value = name
  failure.value = ''
  try {
    await action()
    emit('submitted')
  } catch (error) {
    failure.value = errorMessage(error)
    pending.value = null
  }
}

const answer = (name: string, value: string) =>
  send(name, () => api.answer(props.caseId, props.waiting.id, value))
const review = (status: ReviewDecision) =>
  send(status, () => api.review(props.caseId, props.waiting.id, status, text.value))

const buttonLabel = (name: string, label: string) => (pending.value === name ? '제출 중' : label)
</script>

<template>
  <section class="panel actions">
    <template v-if="waiting.kind === 'clarification'">
      <header class="panel-head">추가 질문</header>
      <div class="panel-body">
        <ol class="questions">
          <li v-for="(question, index) in waiting.questions" :key="index">{{ question }}</li>
        </ol>
        <textarea v-model="text" class="field" maxlength="2000" aria-label="답변" :disabled="sending" />
        <div class="row buttons">
          <button type="button" class="btn btn-fill" :disabled="sending || !text.trim()" @click="answer('answer', text)">
            {{ buttonLabel('answer', '답변 제출') }}
          </button>
          <button type="button" class="btn" :disabled="sending" @click="answer('skip', '')">
            {{ buttonLabel('skip', '답변 없이 보류') }}
          </button>
        </div>
      </div>
    </template>
    <template v-else>
      <header class="panel-head">담당자 검토</header>
      <div class="panel-body">
        <label class="field-label" for="review-feedback">의견</label>
        <textarea id="review-feedback" v-model="text" class="field" maxlength="2000" :disabled="sending" />
        <div class="row buttons">
          <button type="button" class="btn btn-fill" :disabled="sending" @click="review('APPROVED')">
            {{ buttonLabel('APPROVED', '승인') }}
          </button>
          <button
            type="button"
            class="btn"
            :disabled="sending || !text.trim()"
            @click="review('REVISION_REQUESTED')"
          >
            {{ buttonLabel('REVISION_REQUESTED', '수정 요청') }}
          </button>
          <button type="button" class="btn" :disabled="sending" @click="review('REJECTED')">
            {{ buttonLabel('REJECTED', '반려') }}
          </button>
        </div>
      </div>
    </template>
    <p v-if="failure" class="panel-state is-failed">{{ failure }}</p>
  </section>
</template>

<style scoped>
.actions {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 12%, transparent);
}

.questions {
  margin: 0 0 10px;
  padding-left: 20px;
}

.buttons {
  margin-top: 10px;
}

.field-label {
  display: block;
  margin-bottom: 4px;
  color: var(--text-secondary);
}
</style>
