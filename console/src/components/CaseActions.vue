<script setup lang="ts">
import { computed, ref } from 'vue'

import { api, errorMessage, type ReviewDecision, type Waiting } from '@/api'

const props = defineProps<{ caseId: string; waiting: Waiting }>()
const emit = defineEmits<{ submitted: [] }>()

const text = ref('')
/** 보낸 동작. 그 단추의 이름을 「제출 중」으로 바꿔 요청이 접수됐음을 보인다. */
const pending = ref<string | null>(null)
const sending = computed(() => pending.value !== null)
const failure = ref('')

/**
 * 보낸 뒤에는 단추를 다시 열지 않는다. 이 입력란은 사례를 다시 읽어 대기가 바뀌면
 * 사라지거나(실행 중) 새 대기(waiting.id가 다른 새 컴포넌트)로 바뀐다.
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
