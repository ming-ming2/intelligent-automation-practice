<script setup lang="ts">
import { computed, ref } from 'vue'

import type { Report, RetrievedDoc, ReviewRecord, ValidationRecord } from '@/api'
import PublicApiResult from '@/components/PublicApiResult.vue'
import { activeArticles, emergencyNotice } from '@/format'
import { citationName, REVIEW_LABELS } from '@/labels'

const props = defineProps<{
  report: Report
  final: boolean
  docs: RetrievedDoc[]
  validationHistory: ValidationRecord[]
  reviewHistory: ReviewRecord[]
}>()

const docsById = computed(() => new Map(props.docs.map((doc) => [doc.chunk_id, doc])))

/** 출처 표의 순번. 근거 칩의 [번호]와 같다. */
const sourceNumbers = computed(() => new Map(props.report.sources.map((source, index) => [source.chunk_id, index + 1])))

/** 펼친 인용. 「안내 번호:chunk_id」로 기억해 같은 발췌문을 여러 안내에서 따로 펼친다. */
const opened = ref(new Set<string>())

function toggle(key: string) {
  const next = new Set(opened.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  opened.value = next
}

/** 칩은 「[1] 업무처리 규칙 제10조」처럼 짧게 보이고, 문서 전체 제목과 원문은 펼친 인용에서 보인다. */
function citationLabel(chunkId: string, doc: RetrievedDoc | undefined): string {
  const name = doc ? citationName(doc) : chunkId
  const number = sourceNumbers.value.get(chunkId)
  return number ? `[${number}] ${name}` : name
}

const guidance = computed(() =>
  props.report.guidance.map((item, index) => ({
    text: item.text,
    citations: item.chunk_ids.map((chunkId) => {
      const doc = docsById.value.get(chunkId)
      return { key: `${index}:${chunkId}`, chunkId, doc, label: citationLabel(chunkId, doc) }
    }),
  })),
)
</script>

<template>
  <section class="panel report">
    <header class="panel-head">
      {{ final ? '최종 보고서' : '보고서 초안' }}
    </header>
    <div class="panel-body report-body">
      <section>
        <h3>문의 요약</h3>
        <p>{{ report.summary }}</p>
      </section>

      <section v-if="report.emergency.provided">
        <h3>긴급 신고 안내</h3>
        <p class="notice notice-danger">{{ emergencyNotice(report.emergency.notice) }}</p>
      </section>

      <section>
        <h3>공개 API 조회</h3>
        <PublicApiResult :section="report.public_api" />
      </section>

      <section>
        <h3>대응 안내</h3>
        <ol class="guidance">
          <li v-for="(item, index) in guidance" :key="index">
            <p>{{ item.text }}</p>
            <div>
              <button
                v-for="citation in item.citations"
                :key="citation.key"
                type="button"
                class="chip"
                :class="{ 'is-on': opened.has(citation.key) }"
                :aria-expanded="opened.has(citation.key)"
                @click="toggle(citation.key)"
              >
                {{ citation.label }}
              </button>
            </div>
            <template v-for="citation in item.citations" :key="`open-${citation.key}`">
              <blockquote v-if="opened.has(citation.key)" class="excerpt">
                <div v-if="citation.doc" class="excerpt-head">
                  <span>{{ citation.doc.title }}<template v-if="activeArticles(citation.doc.section)"> · {{ activeArticles(citation.doc.section) }}</template></span>
                  <a :href="citation.doc.source_url" target="_blank" rel="noreferrer">원문 보기</a>
                </div>
                <p class="excerpt-text">{{ citation.doc?.content ?? citation.chunkId }}</p>
              </blockquote>
            </template>
          </li>
        </ol>
      </section>

      <section v-if="report.unconfirmed.length">
        <h3>확인되지 않은 정보</h3>
        <ul>
          <li v-for="(item, index) in report.unconfirmed" :key="index">{{ item }}</li>
        </ul>
      </section>

      <section>
        <h3>출처</h3>
        <div class="table-scroll">
          <table class="table">
            <thead>
              <tr>
                <th>번호</th>
                <th>문서</th>
                <th>조문</th>
                <th>기관</th>
                <th>시행·개정 정보</th>
                <th>수집일</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(source, index) in report.sources" :key="source.chunk_id">
                <td class="cell-muted">{{ index + 1 }}</td>
                <td><a :href="source.source_url" target="_blank" rel="noreferrer">{{ source.title }}</a></td>
                <td>{{ activeArticles(source.section) || '-' }}</td>
                <td>{{ source.publisher }}</td>
                <td class="cell-muted">{{ source.version || '-' }}</td>
                <td class="cell-muted">{{ source.retrieved_at }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="validationHistory.length">
        <h3>근거 검증 이력</h3>
        <ol class="history">
          <li v-for="(record, index) in validationHistory" :key="index">
            <span class="tag" :class="record.passed ? 'tone-ok' : 'tone-warn'">{{ record.passed ? '통과' : '실패' }}</span>
            <ul v-if="record.issues.length">
              <li v-for="(issue, issueIndex) in record.issues" :key="issueIndex">{{ issue }}</li>
            </ul>
          </li>
        </ol>
      </section>

      <section v-if="reviewHistory.length">
        <h3>담당자 검토 이력</h3>
        <ol class="history">
          <li v-for="(record, index) in reviewHistory" :key="index">
            <span class="tag tone-accent">{{ REVIEW_LABELS[record.status] }}</span>
            <span v-if="record.feedback">{{ record.feedback }}</span>
          </li>
        </ol>
      </section>
    </div>
  </section>
</template>

<style scoped>
.report-body {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

h3 {
  margin: 0 0 6px;
  font-size: 13px;
  color: var(--text-secondary);
}

p {
  margin: 0 0 6px;
}

.guidance {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding-left: 20px;
}

.guidance p {
  margin-bottom: 2px;
}

.excerpt {
  margin: 6px 0 0;
  padding: 8px 12px;
  color: var(--text-secondary);
  background: var(--bg-secondary);
  border-left: 3px solid var(--accent-fill-active);
  font-size: 12.5px;
}

.excerpt-head {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-bottom: 4px;
  color: var(--text-primary);
  font-weight: 500;
}

.excerpt-text {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.history {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding-left: 20px;
}

.history ul {
  margin: 4px 0 0;
  padding-left: 18px;
  color: var(--text-secondary);
}

ul {
  margin: 0;
  padding-left: 18px;
}
</style>
