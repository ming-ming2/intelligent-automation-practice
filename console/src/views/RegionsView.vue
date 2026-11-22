<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { api, errorMessage, type RegionSource, type RegionTarget, type RegionTotals } from '@/api'
import RegionMap from '@/components/RegionMap.vue'

const source = ref<RegionSource>('ALERT')
const target = ref<RegionTarget>('010')
const result = ref<RegionTotals>()
const failure = ref('')
const loading = ref(false)
const selected = ref('')
let revision = 0

const rows = computed(() => [...(result.value?.regions ?? [])]
  .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'ko')))
const counts = computed(() => Object.fromEntries(rows.value.map(({ name, count }) => [name, count])))
const maximum = computed(() => Math.max(1, ...rows.value.map(({ count }) => count)))
const time = computed(() => result.value && new Intl.DateTimeFormat('ko-KR', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Seoul',
}).format(new Date(result.value.queried_at)))

async function load() {
  const request = ++revision
  failure.value = ''
  loading.value = true
  try {
    const response = await api.getRegionTotals(source.value, target.value)
    if (request === revision) result.value = response
  } catch (error) {
    if (request === revision) failure.value = errorMessage(error)
  } finally {
    if (request === revision) loading.value = false
  }
}

watch([source, target], () => {
  result.value = undefined
  selected.value = ''
  void load()
}, { immediate: true })
</script>

<template>
  <div class="page">
    <section class="panel region-panel">
      <header class="panel-head">
        공개 실종정보 현황
        <span class="spacer" />
        <span v-if="result && !result.complete" class="tag tone-warn">부분 집계</span>
        <span v-if="result?.mock" class="tag tone-warn">모의 데이터</span>
      </header>
      <div class="region-controls">
        <label for="region-source">공개 목록</label>
        <select id="region-source" v-model="source" class="field">
          <option value="ALERT">실종경보</option>
          <option value="SEARCH">실종검색</option>
        </select>
        <label for="region-target">대상</label>
        <select id="region-target" v-model="target" class="field">
          <option value="010">아동</option>
          <option value="060">지적장애인</option>
          <option value="070">치매질환자</option>
        </select>
        <button class="btn" type="button" :disabled="loading" @click="load">{{ loading ? '조회 중' : '다시 조회' }}</button>
      </div>
      <p v-if="failure" class="panel-state is-failed" role="status">{{ failure }}</p>
      <p v-if="loading && !result" class="panel-state" role="status">불러오는 중</p>
      <template v-if="result">
        <p v-if="!result.complete" class="region-coverage" role="status">
          수신 {{ result.received }}건<span v-if="result.reported_total !== null"> / 공개 API 전체 {{ result.reported_total }}건</span>
        </p>
        <div class="region-layout">
          <RegionMap :counts="counts" :selected="selected" @select="selected = $event" />
          <aside class="region-list" aria-label="시·도별 등록 건수">
            <div class="totals">
              <div class="total-block">
                <span>공개 목록 등록 건수</span>
                <strong>{{ result.total.toLocaleString('ko-KR') }}<small>건</small></strong>
              </div>
              <div class="unknown-block">
                <span>지역 미상</span>
                <strong>{{ result.unknown.toLocaleString('ko-KR') }}<small>건</small></strong>
              </div>
            </div>
            <div class="region-row-heading"><span>시·도</span><span>등록 건수</span></div>
            <ol>
              <li v-for="region in rows" :key="region.name">
                <button class="region-row" type="button" :aria-pressed="region.name === selected" @click="selected = region.name">
                  <span>{{ region.name }}</span>
                  <span class="count-track" aria-hidden="true"><span :style="{ width: (region.count / maximum * 100) + '%' }" /></span>
                  <strong>{{ region.count.toLocaleString('ko-KR') }}</strong>
                </button>
              </li>
            </ol>
          </aside>
        </div>
        <footer class="region-footer">
          <div>자료 출처: 경찰청 · 조회 <time :datetime="result.queried_at">{{ time }}</time> (KST)<span v-if="result.cached"> · 저장된 결과</span></div>
          <div>
            시·도 경계(2021) ·
            <a href="https://www.geoboundaries.org/api/current/gbOpen/KOR/ADM1/" target="_blank" rel="noreferrer">geoBoundaries</a>
            (<a href="https://www.naturalearthdata.com/about/terms-of-use/" target="_blank" rel="noreferrer">Natural Earth</a>)
          </div>
        </footer>
      </template>
    </section>
  </div>
</template>

<style scoped>
.region-panel { overflow: hidden; }
.region-controls { display: flex; gap: 8px; padding: 8px var(--panel-padding); flex-wrap: wrap; align-items: center; border-bottom: 1px solid var(--border-soft); background: var(--bg-secondary); }
.region-controls .field { width: auto; min-width: 128px; }
.region-controls label:not(:first-child) { margin-inline-start: 8px; }
.region-coverage { margin: 0; padding: 7px var(--panel-padding); border-bottom: 1px solid var(--border-soft); color: var(--tone-warn); }
.region-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(235px, 27%); }
.region-list { min-width: 0; border-left: 1px solid var(--border-soft); }
.region-list ol { margin: 0; padding: 0; list-style: none; }
.totals { display: grid; grid-template-columns: 1.4fr 1fr; border-bottom: 1px solid var(--border-soft); }
.total-block, .unknown-block { display: grid; gap: 1px; padding: 8px var(--panel-padding); }
.unknown-block { border-left: 1px solid var(--border-soft); }
.totals span, .region-row-heading { color: var(--text-secondary); font-size: 11.5px; }
.totals strong { font-size: 21px; font-variant-numeric: tabular-nums; }
.totals small { margin-inline-start: 3px; font-size: 11px; }
.region-row-heading { display: flex; justify-content: space-between; padding: 6px var(--panel-padding); border-bottom: 1px solid var(--border-soft); background: var(--bg-secondary); }
.region-row { display: grid; grid-template-columns: minmax(100px, 1.55fr) minmax(24px, 1fr) 25px; gap: 8px; align-items: center; width: 100%; text-align: left; padding: 5px var(--panel-padding); border: 0; border-bottom: 1px solid var(--border-soft); background: none; cursor: pointer; font-size: 12px; }
.region-row strong { text-align: end; font-family: var(--font-mono); }
.count-track { height: 4px; border-radius: var(--radius-sm); background: var(--border-soft); }
.count-track span { display: block; height: 100%; border-radius: inherit; background: var(--accent-fill-active); }
.region-row:hover { background: var(--hover-soft); }
.region-row[aria-pressed='true'] { background: var(--pick-soft); box-shadow: inset 2px 0 var(--accent); }
.region-row[aria-pressed='true'] .count-track span { background: var(--accent); }
.region-footer { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 4px 8px; padding: 8px var(--panel-padding); border-top: 1px solid var(--border-soft); color: var(--text-muted); font-size: 11.5px; }
@media (max-width: 900px) { .region-layout { grid-template-columns: minmax(0, 1fr); } .region-list { border-left: 0; } }
</style>
