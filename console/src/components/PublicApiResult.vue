<script setup lang="ts">
import type { PublicApiSection } from '@/api'
import { formatTime } from '@/format'
import { API_STATUS_LABELS, API_TARGET_LABELS, CONDITION_LABELS, TARGET_CODE_LABELS } from '@/labels'

/** 공개 API 조회 결과. 보고서와, 보고서 없이 끝난 사례 상세가 함께 쓴다(PRD 6.1·6.2의 표시 문구 포함). */
defineProps<{ section: PublicApiSection }>()

function conditionValue(key: string, value: string | string[]): string {
  const values = Array.isArray(value) ? value : [value]
  return key === 'writngTrgetDscds' ? values.map((code) => TARGET_CODE_LABELS[code] ?? code).join(', ') : values.join(', ')
}
</script>

<template>
  <div class="public-api">
    <div class="row">
      <span class="tag">{{ API_STATUS_LABELS[section.status] }}</span>
      <span v-if="section.target" class="cell-muted">
        {{ API_TARGET_LABELS[section.target] }} · {{ formatTime(section.queried_at) }}
        <template v-if="section.total_count !== undefined"> · {{ section.total_count }}건</template>
      </span>
    </div>
    <p>{{ section.notice }}</p>
    <dl v-if="section.conditions && Object.keys(section.conditions).length" class="facts">
      <template v-for="(value, key) in section.conditions" :key="key">
        <dt>{{ CONDITION_LABELS[key] ?? key }}</dt>
        <dd>{{ conditionValue(String(key), value) }}</dd>
      </template>
    </dl>
    <!-- 결과 목록은 접어 두어 보고서의 대응 안내가 멀어지지 않게 한다. 필수 문구와 출처 표기는 접지 않는다. -->
    <details v-if="section.items?.length" class="items">
      <summary>조회 결과 {{ section.items.length }}건</summary>
      <div class="table-scroll">
        <table class="table">
          <thead>
            <tr>
              <th>발생일</th>
              <th>발생 장소</th>
              <th>발생 당시 나이</th>
              <th>성별</th>
              <th>대상</th>
              <th>옷차림</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in section.items" :key="index">
              <td>{{ item.occrde }}</td>
              <td>{{ item.occrAdres }}</td>
              <td>{{ item.age }}</td>
              <td>{{ item.sexdstnDscd }}</td>
              <td>{{ TARGET_CODE_LABELS[item.writngTrgetDscd ?? ''] ?? item.writngTrgetDscd }}</td>
              <td>{{ item.alldressingDscd }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
    <p v-if="section.error" class="cell-muted mono">{{ section.error }}</p>
    <p v-if="section.attribution" class="cell-muted">{{ section.attribution }}</p>
  </div>
</template>

<style scoped>
.public-api {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

p {
  margin: 0;
}

.items summary {
  width: fit-content;
  color: var(--accent);
  cursor: pointer;
}

.items .table-scroll {
  margin-top: 6px;
}
</style>
