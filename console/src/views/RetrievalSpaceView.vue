<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { api, errorMessage, type EmbeddingSpace, type RetrievalSpace } from '@/api'
import EmbeddingSpaceCanvas from '@/components/EmbeddingSpace.vue'
import { DOCUMENT_SHORT_NAMES } from '@/labels'

const props = defineProps<{ caseId?: string }>()
const space = ref<EmbeddingSpace>()
const retrieval = ref<RetrievalSpace>()
const failed = ref('')
const roundIndex = ref(0)
const queryIndex = ref(0)
const stage = ref(0)
const selected = ref('')
const documentFilter = ref('')
const playing = ref(false)
const stageLabels = ['전체 발췌문', '검색 결과', '근거 판단', '보고서 인용']
const palette = ['#74dab5', '#77c4ff', '#ffbc82', '#bdabff', '#ff9cb6']
let playback: ReturnType<typeof setInterval> | undefined
let revision = 0

const round = computed(() => retrieval.value?.rounds[roundIndex.value])
const query = computed(() => round.value?.queries[queryIndex.value] ?? null)
const accepted = computed(() => round.value?.assessment?.relevant_chunk_ids ?? [])
const excluded = computed(() => round.value?.assessment?.excluded_chunk_ids ?? [])
const candidates = computed(() => round.value?.assessment?.candidate_chunk_ids)
const cited = computed(() => retrieval.value?.cited ?? [])
const byId = computed(() => new Map(space.value?.points.map((point) => [point.chunk_id, point])))
const point = computed(() => byId.value.get(selected.value))
const acceptedTopics = computed(() => Object.entries(round.value?.assessment?.covered ?? {})
  .filter(([, ids]) => ids.includes(selected.value)).map(([topic]) => topic))
const documents = computed(() => [...new Map(space.value?.points.map((p) => [p.document_id, p.title]))])
const colors = computed(() => Object.fromEntries(documents.value.map(([id], i) => [id, palette[i % palette.length]])))
const documentCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const item of space.value?.points ?? []) counts.set(item.document_id, (counts.get(item.document_id) ?? 0) + 1)
  return counts
})
const shownPoints = computed(() => space.value?.points.filter((p) => !documentFilter.value || p.document_id === documentFilter.value) ?? [])
const stageCounts = computed(() => [
  space.value?.points.length,
  query.value?.hits.length,
  round.value?.assessment ? accepted.value.length : undefined,
  retrieval.value?.report_status ? cited.value.length : undefined,
])
const hits = computed(() => query.value?.hits.map((hit) => ({ ...hit, point: byId.value.get(hit.chunk_id) })) ?? [])

function pointLabel(item: EmbeddingSpace['points'][number]) {
  if (item.section) return item.section
  const ending = item.chunk_id.match(/-(\d+)$/)?.[1]
  return ending === undefined ? item.title : item.title + ' · 발췌문 ' + (Number(ending) + 1)
}

function judgment(id: string) {
  if (excluded.value.includes(id)) return { label: '적용 대상 불일치', tone: 'excluded' }
  if (accepted.value.includes(id)) return { label: '근거 채택', tone: 'accepted' }
  if (candidates.value && !candidates.value.includes(id)) return { label: '이번 검색 결과에 없음', tone: 'neutral' }
  if (!candidates.value && !round.value?.queries.some((item) => item.hits.some((hit) => hit.chunk_id === id))) {
    return { label: '검색 여부 확인 불가', tone: 'neutral' }
  }
  return { label: '근거 미채택', tone: 'neutral' }
}

async function load() {
  const request = ++revision
  space.value = undefined
  retrieval.value = undefined
  failed.value = ''
  selected.value = ''
  documentFilter.value = ''
  useStage(0)
  try {
    const [coordinates, caseSearch] = await Promise.all([
      api.getEmbeddingSpace(),
      props.caseId ? api.getRetrievalSpace(props.caseId) : undefined,
    ])
    if (request !== revision) return
    space.value = coordinates
    retrieval.value = caseSearch
    roundIndex.value = 0
    queryIndex.value = 0
    stage.value = round.value ? 1 : 0
  } catch (error) {
    if (request === revision) failed.value = errorMessage(error)
  }
}

function stopPlayback() {
  clearInterval(playback)
  playing.value = false
}

function useStage(index: number) {
  stopPlayback()
  if (index > 0) documentFilter.value = ''
  stage.value = index
}

function play() {
  if (playing.value) {
    stopPlayback()
    return
  }
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    useStage(stage.value < stageLabels.length - 1 ? stage.value + 1 : 0)
    return
  }
  useStage(0)
  documentFilter.value = ''
  playing.value = true
  playback = setInterval(() => {
    stage.value += 1
    if (stage.value === stageLabels.length - 1) stopPlayback()
  }, 1250)
}

function chooseRound() {
  queryIndex.value = 0
  chooseQuery()
}

function chooseQuery() {
  selected.value = ''
  useStage(1)
}

function chooseDocument(id: string) {
  documentFilter.value = documentFilter.value === id ? '' : id
  if (documentFilter.value && point.value?.document_id !== documentFilter.value) selected.value = ''
}

function selectPoint(id: string) {
  const item = byId.value.get(id)
  if (item && documentFilter.value && item.document_id !== documentFilter.value) documentFilter.value = ''
  selected.value = id
}

watch(() => props.caseId, load, { immediate: true })
onBeforeUnmount(stopPlayback)
</script>

<template>
  <div class="page space-page">
    <section class="panel workspace" aria-labelledby="space-title">
      <header class="panel-head">
        <h1 id="space-title">{{ caseId ? '검색 근거' : '문서 분포' }}</h1>
        <span class="spacer" />
        <RouterLink class="btn back-link" :to="caseId ? { name: 'Case', params: { caseId } } : { name: 'Documents' }">
          {{ caseId ? '사례 상세' : '근거 문서' }}
        </RouterLink>
      </header>
      <div v-if="failed" class="panel-state is-failed row">
        {{ failed }} <button class="btn" type="button" @click="load">다시 불러오기</button>
      </div>
      <p v-else-if="!space" class="panel-state" role="status">불러오는 중</p>
      <p v-else-if="!space.points.length" class="panel-state">발췌문 없음</p>
      <template v-else>
      <div v-if="round" class="timeline">
        <nav class="stages" aria-label="근거 처리 단계">
          <button v-for="(label, index) in stageLabels" :key="label" class="btn"
            :class="{ 'btn-fill': stage === index }"
            :aria-pressed="stage === index" type="button" @click="useStage(index)">
            <span>{{ label }}</span>
            <span v-if="stageCounts[index] !== undefined" class="stage-count" aria-hidden="true">{{ stageCounts[index] }}</span>
          </button>
        </nav>
        <button class="btn replay" type="button" @click="play">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path v-if="playing" d="M5 3h2v10H5zm4 0h2v10H9z"/>
            <path v-else d="M5 2.5v11l8-5.5z"/>
          </svg>
          {{ playing ? '일시 정지' : '다시 재생' }}
        </button>
      </div>
      <div v-if="retrieval?.legacy || (retrieval && !round)" class="workspace-notice">
        {{ retrieval.legacy ? '이전 사례의 검색 결과입니다. 검색어 좌표와 검색 차수는 저장되지 않았습니다.' : '검색 기록 없음' }}
      </div>

      <div class="space-layout">
        <EmbeddingSpaceCanvas :points="space.points" :colors="colors" :selected="selected"
          :query="query" :accepted="accepted" :excluded="excluded" :cited="cited" :stage="stage"
          :document-filter="documentFilter" @select="selectPoint">
          <div class="canvas-caption">
            <p v-if="stage >= 1 && query"><span class="query-symbol" aria-hidden="true" />{{ query.query }}</p>
            <p v-else-if="documentFilter">{{ DOCUMENT_SHORT_NAMES[documentFilter] || documents.find(([id]) => id === documentFilter)?.[1] }} · 발췌문 {{ shownPoints.length }}개</p>
            <p v-else>{{ documents.length }}개 문서 · 발췌문 {{ space.points.length }}개</p>
          </div>
          <div class="canvas-footer">
            <div class="canvas-status">
              <span v-if="stage >= 1 && query?.position"><i class="query-symbol" /> 검색어</span>
              <span v-if="stage >= 2 && accepted.length"><i class="status-dot accepted" /> 근거 채택</span>
              <span v-if="stage >= 2 && excluded.length"><i class="status-dot excluded" /> 적용 대상 불일치</span>
              <span v-if="stage >= 3 && cited.length"><i class="status-dot cited" /> 보고서 인용</span>
            </div>
            <div v-if="caseId && stage === 0" class="source-filters" aria-label="문서 필터">
              <button v-for="[id, title] in documents" :key="id" type="button"
                :aria-pressed="id === documentFilter" :title="title" @click="chooseDocument(id)">
                <span class="document-dot" :style="{ backgroundColor: colors[id] }" />
                {{ DOCUMENT_SHORT_NAMES[id] || title }}
              </button>
            </div>
          </div>
        </EmbeddingSpaceCanvas>

        <aside class="space-detail" aria-label="근거 정보">
          <section v-if="!caseId" class="rail-section">
            <h2>문서별 발췌문</h2>
            <div class="source-filters document-list" aria-label="문서 필터">
              <button v-for="[id, title] in documents" :key="id" type="button"
                :aria-pressed="id === documentFilter" @click="chooseDocument(id)">
                <span class="document-dot" :style="{ backgroundColor: colors[id] }" />
                <span>{{ title }}</span>
                <span class="document-count">{{ documentCounts.get(id) }}</span>
              </button>
            </div>
          </section>
          <section v-if="round" class="rail-section query-section">
            <div class="rail-heading">
              <h2>검색 기록</h2>
              <select v-model.number="roundIndex" class="field round-select" aria-label="검색 차수" @change="chooseRound">
                <option v-for="(item, index) in retrieval?.rounds" :key="index" :value="index">
                  {{ item.round === null ? '저장된 결과' : item.round + '차 검색' }}
                </option>
              </select>
            </div>
            <label v-if="round.queries.length" for="query">검색어</label>
            <select v-if="round.queries.length" id="query" class="field" v-model.number="queryIndex" @change="chooseQuery">
              <option v-for="(item, index) in round.queries" :key="index" :value="index">{{ item.query }}</option>
            </select>
            <div v-if="stage >= 1 && hits.length" class="hit-label"><span>검색 결과</span><span>유사도</span></div>
            <ul v-if="stage >= 1 && hits.length" class="hit-list">
              <li v-for="hit in hits" :key="hit.chunk_id">
                <button class="hit" type="button" :aria-pressed="selected === hit.chunk_id"
                  :disabled="!hit.point" @click="selectPoint(hit.chunk_id)">
                  <span class="hit-rank">{{ hit.rank ?? '–' }}</span>
                  <span class="hit-text">
                    <span>{{ hit.point ? pointLabel(hit.point) : hit.chunk_id }}</span>
                    <small v-if="stage >= 3 && cited.includes(hit.chunk_id)" class="cited">보고서 인용</small>
                    <small v-else-if="stage >= 2 && round.assessment" :class="judgment(hit.chunk_id).tone">{{ judgment(hit.chunk_id).label }}</small>
                  </span>
                  <span class="hit-score">{{ hit.score.toFixed(3) }}</span>
                </button>
              </li>
            </ul>
            <p v-if="stage >= 1 && !hits.length" class="rail-note">검색 결과 없음</p>
            <p v-if="stage >= 1 && query && !query.position && !retrieval?.legacy" class="rail-note">검색어 좌표 없음</p>
            <p v-if="stage >= 2 && !round.assessment" class="rail-note">이 검색의 근거 판단 기록 없음</p>
            <p v-if="stage >= 3 && !cited.length" class="rail-note">보고서 인용 없음</p>
          </section>

          <section class="rail-section point-section">
            <h2><label for="point">발췌문</label></h2>
            <select id="point" class="field" :value="selected" @change="selectPoint(($event.target as HTMLSelectElement).value)">
              <option value="">발췌문 선택</option>
              <option v-for="item in shownPoints" :key="item.chunk_id" :value="item.chunk_id">{{ pointLabel(item) }}</option>
            </select>
            <div v-if="point" class="selected-point" :style="{ '--point-color': colors[point.document_id] }">
              <p class="point-source"><span class="document-dot" />{{ point.title }}</p>
              <h3 v-if="point.section">{{ point.section }}</h3>
              <div v-if="stage >= 2 && (round?.assessment || cited.includes(point.chunk_id))" class="point-status">
                <span v-if="round?.assessment" :class="judgment(point.chunk_id).tone">{{ judgment(point.chunk_id).label }}</span>
                <span v-if="stage >= 3 && cited.includes(point.chunk_id)" class="cited">
                  {{ retrieval?.report_status === 'final' ? '최종 보고서 인용' : '보고서 초안 인용' }}
                </span>
              </div>
              <p v-if="stage >= 2 && acceptedTopics.length" class="rail-note">{{ acceptedTopics.join(' · ') }}</p>
              <p class="excerpt">{{ point.excerpt }}</p>
              <small class="point-id">{{ point.chunk_id }}</small>
            </div>
          </section>
        </aside>
      </div>
      <footer class="projection-note">
        <span>PCA 3축 설명 분산 <strong>{{ (space.explained_variance * 100).toFixed(1) }}%</strong></span>
        <span>검색 순위·유사도는 원본 임베딩 기준</span>
      </footer>
      </template>
    </section>
  </div>
</template>

<style scoped>
.workspace { overflow: hidden; }
.workspace h1, .workspace h2 { margin: 0; font-size: inherit; }
.back-link { display: inline-flex; align-items: center; text-decoration: none; font-weight: 500; }
.timeline { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px var(--panel-padding); border-bottom: 1px solid var(--border-soft); background: var(--bg-secondary); }
.stages { display: flex; flex-wrap: wrap; gap: 5px; }
.stages button, .replay { display: inline-flex; align-items: center; gap: 7px; }
.stage-count { font: 10px var(--font-mono); opacity: 0.86; }
.replay { flex: none; }
.replay svg { width: 13px; height: 13px; fill: currentColor; }
.workspace-notice { padding: 8px var(--panel-padding); border-bottom: 1px solid var(--border-soft); color: var(--text-secondary); font-size: 12px; }
.space-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(280px, 29%); }
.canvas-caption { position: absolute; top: 16px; left: 15px; max-width: calc(100% - 145px); pointer-events: none; }
.canvas-caption p { display: flex; align-items: baseline; gap: 8px; margin: 0; color: #d0e1ea; font-size: 12px; overflow-wrap: anywhere; }
.query-symbol { display: inline-block; flex: none; width: 7px; height: 7px; transform: rotate(45deg); background: #83e9ff; box-shadow: 0 0 10px #83e9ff80; }
.canvas-footer { position: absolute; inset: auto 15px 12px; display: grid; gap: 8px; pointer-events: none; }
.canvas-status { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; color: #d0e1ea; font-size: 11px; }
.canvas-status span { display: inline-flex; gap: 6px; align-items: center; }
.status-dot, .document-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex: none; }
.status-dot { border: 1px solid currentColor; box-shadow: 0 0 7px currentColor; }
.status-dot.accepted { color: #8af2bd; }
.status-dot.excluded { color: #ffad9b; background: currentColor; }
.status-dot.cited { color: #ffcf86; }
.source-filters { display: flex; flex-wrap: wrap; gap: 5px; pointer-events: auto; }
.source-filters button { display: inline-flex; gap: 6px; align-items: center; padding: 5px 7px; border: 1px solid #2b4056; border-radius: var(--radius-sm); background: #101b2ce0; color: #d7e5ed; cursor: pointer; font-size: 10px; }
.source-filters button:hover, .source-filters button[aria-pressed='true'] { border-color: var(--accent-fill); color: #fff; }
.space-detail { min-width: 0; max-height: clamp(540px, 66vh, 760px); overflow-y: auto; border-left: 1px solid var(--border-soft); background: var(--bg-card); }
.rail-section { padding: 12px var(--panel-padding); }
.rail-section + .rail-section { border-top: 1px solid var(--border-soft); }
.rail-heading, .hit-label { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.workspace .rail-section h2 { margin: 0 0 8px; font-size: 13px; }
.workspace .rail-heading h2 { margin: 0; }
.rail-section label, .hit-label { color: var(--text-secondary); font-size: 11.5px; }
.rail-section h2 label { color: inherit; font-size: inherit; }
.rail-section select { display: block; width: 100%; margin-top: 4px; font-size: 12px; }
.rail-heading .round-select { width: auto; max-width: 48%; margin: 0 0 6px; }
.hit-label { margin: 11px 3px 2px; }
.hit-list { padding: 0; margin: 0; list-style: none; }
.hit { display: grid; grid-template-columns: 19px minmax(0, 1fr) auto; gap: 6px; align-items: start; width: 100%; padding: 7px 5px; border: 0; border-bottom: 1px solid var(--border-soft); background: none; color: inherit; cursor: pointer; text-align: start; font-size: 12px; }
.hit:disabled { opacity: 0.55; cursor: default; }
.hit:hover:not(:disabled) { background: var(--hover-soft); }
.hit[aria-pressed='true'] { background: var(--pick-soft); box-shadow: inset 2px 0 var(--accent); }
.hit-rank, .hit-score { font-family: var(--font-mono); color: var(--accent); font-variant-numeric: tabular-nums; }
.hit-text { overflow-wrap: anywhere; }
.hit-text small { display: block; margin-top: 2px; color: var(--text-muted); }
.hit-text .accepted, .point-status .accepted { color: var(--tone-ok); }
.hit-text .excluded, .point-status .excluded, .hit-text .cited, .point-status .cited { color: var(--tone-warn); }
.rail-note { margin: 7px 0 0; color: var(--text-muted); font-size: 11.5px; }
.selected-point { margin-top: 10px; padding: 10px; border: 1px solid var(--border-soft); border-left: 2px solid var(--accent-fill-active); border-radius: var(--radius); background: var(--bg-secondary); overflow-wrap: anywhere; }
.point-source { display: flex; gap: 6px; align-items: baseline; margin: 0; font-size: 12px; font-weight: 700; }
.point-source .document-dot { background: var(--point-color); }
.selected-point h3 { margin: 5px 0 0; font-size: 13px; }
.point-status { display: flex; gap: 4px 7px; flex-wrap: wrap; margin-top: 7px; }
.point-status span { padding: 1px 5px; border: 1px solid var(--border-color); border-radius: var(--radius-sm); font-size: 10.5px; }
.excerpt { margin: 8px 0 6px; color: var(--text-secondary); white-space: pre-line; font-size: 12px; line-height: 1.65; }
.point-id { color: var(--text-muted); font-family: var(--font-mono); font-size: 10px; }
.document-list { display: grid; gap: 0; }
.document-list button { display: grid; grid-template-columns: 8px minmax(0, 1fr) auto; width: 100%; padding: 8px 4px; border: 0; border-bottom: 1px solid var(--border-soft); background: var(--bg-card); color: inherit; text-align: start; font-size: 12px; }
.document-list button:hover { background: var(--hover-soft); color: inherit; }
.document-list button[aria-pressed='true'] { background: var(--pick-soft); color: inherit; }
.document-count { color: var(--text-muted); font-family: var(--font-mono); }
.projection-note { display: flex; justify-content: space-between; gap: 4px 8px; flex-wrap: wrap; padding: 8px var(--panel-padding); border-top: 1px solid var(--border-soft); color: var(--text-muted); font-size: 11.5px; }
.projection-note strong { color: var(--text-secondary); }
@media (max-width: 960px) {
  .space-layout { grid-template-columns: minmax(0, 1fr); }
  .space-detail { max-height: none; overflow: visible; border-left: 0; border-top: 1px solid var(--border-soft); }
}
@media (max-width: 760px) {
  .timeline { align-items: start; padding-inline: 8px; }
  .stages button { padding-inline: 7px; gap: 4px; font-size: 11px; }
  .replay { padding-inline: 6px; }
  .stage-count { display: none; }
  .canvas-caption { left: 12px; top: 14px; }
}
</style>
