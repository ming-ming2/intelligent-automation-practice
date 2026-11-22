<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { api, errorMessage, type OfficialDocument } from '@/api'

const documents = ref<OfficialDocument[] | null>(null)
const selectedId = ref<string | null>(null)
const failure = ref('')

async function load() {
  failure.value = ''
  try {
    documents.value = await api.listDocuments()
    selectedId.value = documents.value[0]?.document_id ?? null
  } catch (error) {
    failure.value = errorMessage(error)
  }
}

onMounted(load)

const selected = computed(() => documents.value?.find((doc) => doc.document_id === selectedId.value) ?? null)

const guideHeadings = [
  '자녀에 관한 정보들을 기억해 주세요.',
  '아이들에게 이것만큼은 꼭 가르쳐 주세요.',
  '낯선 사람을 따라가지 않도록 주의시켜 주세요.',
  '발견 시 대처법',
  '장애실종아동 구별 방법',
  '행동수칙',
  '선정 및 지원사항',
  '실종예방 사전등록 신청 안내',
  '실종예방 사전등록 신청 방법',
  '사전등록을 이용해 아동등을 찾는 방법은?',
  '실종예방',
  '부모님이 알아두세요.',
  '실종예방 사전등록을 신청해 주세요.',
  '자녀를 집에 혼자 두지 마세요.',
  '항상 자녀와 함께 다니세요.',
  '실종아동 예방용품을 활용하세요.',
  '자녀의 하루 일과와 친한 친구들을 알아두세요.',
  '정기적으로 자녀사진을 찍어 두세요.',
  '밖에 나갈 때는 누구랑 어디에 가는지 꼭 이야기 하도록 가르쳐 주세요.',
  '길을 잃은 아이를 발견하게 되면 다음과 같이 해주세요',
  '언어적 특성',
  '신체 및 건강상 특성',
  '실종예방 사전등록 제도란?',
  '실종예방 사전등록이 필요한 이유',
  '안전Dream 홈페이지 신청 방법',
  '경찰서, 지구대(파출소) 방문 신청 방법',
  '어린이집·유치원 방문 신청 방법',
  '사전등록 자료 보관',
  '아동안전지킴이집은',
  '아동안전지킴이집 업주의 임무',
  '아동안전지킴이집의 자격',
  '아동안전지킴이집으로서의 위촉',
  '아동안전지킴이집의 해촉',
  '아동안전지킴이집으로 위촉이 되면',
]

const guideLists = new Set([
  '사전등록을 이용해 아동등을 찾는 방법은?',
  '아동안전지킴이집 업주의 임무',
  '아동안전지킴이집의 자격',
  '아동안전지킴이집의 해촉',
  '아동안전지킴이집으로 위촉이 되면',
])

type ContentBlock =
  | { kind: 'heading' | 'paragraph' | 'note' | 'clause' | 'subclause'; text: string }
  | { kind: 'steps' | 'bullets'; items: string[][] }

function chunkTitle(chunk: OfficialDocument['chunks'][number], index: number) {
  if (chunk.section) return chunk.section
  for (const line of chunk.content.split('\n')) {
    const text = line.trim()
    const heading = guideHeadings.find((title) => text === title || text.startsWith(`${title} `))
    if (heading) return heading
  }
  return `본문 ${index + 1}`
}

function contentBlocks(chunk: OfficialDocument['chunks'][number], index: number): ContentBlock[] {
  const blocks: ContentBlock[] = []
  const title = chunkTitle(chunk, index)
  let list: Extract<ContentBlock, { items: string[][] }> | undefined
  const lines = chunk.content
    .replace(/^실종예방 사전등록 신청 방법[ \t]+안전Dream 홈페이지 신청 방법$/gm,
      '실종예방 사전등록 신청 방법\n안전Dream 홈페이지 신청 방법')
    .replace(/^장애실종아동 구별 방법[ \t]+언어적 특성$/gm, '장애실종아동 구별 방법\n언어적 특성')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)

  for (const [lineIndex, line] of lines.entries()) {
    if (!chunk.section && guideHeadings.includes(line)) {
      list = undefined
      // A search chunk can end at a heading whose body appears in the following chunk.
      const nextChunk = selected.value?.chunks[index + 1]
      if (lineIndex === lines.length - 1 && nextChunk?.content.split(/\r?\n/).some((part) => part.trim() === line)) {
        continue
      }
      if (lineIndex > 0 || line !== title) blocks.push({ kind: 'heading', text: line })
      if (guideLists.has(line)) {
        list = { kind: 'bullets', items: [] }
        blocks.push(list)
      }
    } else if (!chunk.section && line === '단계') {
      if (list?.kind !== 'steps') {
        list = { kind: 'steps', items: [] }
        blocks.push(list)
      }
      list.items.push([])
    } else if (line.startsWith('※') || /^\[[^\]]+\]$/.test(line)) {
      list = undefined
      blocks.push({ kind: 'note', text: line })
    } else if (list?.kind === 'steps') {
      list.items.at(-1)?.push(line)
    } else if (list?.kind === 'bullets') {
      list.items.push([line])
    } else if (chunk.section && /^[가-힣]\.\s/.test(line)) {
      blocks.push({ kind: 'subclause', text: line })
    } else if (chunk.section && /^\d+\.\s/.test(line)) {
      blocks.push({ kind: 'clause', text: line })
    } else {
      blocks.push({ kind: 'paragraph', text: line })
    }
  }
  return blocks
}
</script>

<template>
  <div class="page">
    <div class="columns">
      <section class="panel">
        <header class="panel-head">
          문서
          <span class="spacer" />
          <RouterLink class="btn" :to="{ name: 'EmbeddingSpace' }">문서 분포</RouterLink>
        </header>
        <ul v-if="documents?.length" class="doc-list">
          <li v-for="doc in documents" :key="doc.document_id">
            <button
              type="button"
              class="doc-item"
              :class="{ 'is-active': doc.document_id === selectedId }"
              :aria-pressed="doc.document_id === selectedId"
              @click="selectedId = doc.document_id"
            >
              <span class="doc-title">{{ doc.title }}</span>
              <span class="cell-muted">{{ doc.publisher }}</span>
            </button>
          </li>
        </ul>
        <div v-if="documents?.length" class="panel-body doc-picker">
          <select v-model="selectedId" class="field" aria-label="근거 문서 선택">
            <option v-for="doc in documents" :key="doc.document_id" :value="doc.document_id">
              {{ doc.title }}
            </option>
          </select>
        </div>
        <div v-else-if="failure" class="panel-state is-failed row">
          {{ failure }}
          <button type="button" class="btn" @click="load">다시 불러오기</button>
        </div>
        <p v-else class="panel-state">{{ documents === null ? '불러오는 중' : '근거 문서 없음' }}</p>
      </section>

      <section v-if="selected" :key="selected.document_id" class="panel">
        <header class="panel-head doc-head">
          {{ selected.title }}
          <span class="spacer" />
          <a :href="selected.source_url" target="_blank" rel="noreferrer" class="source-link">원문 보기</a>
        </header>
        <div class="panel-body">
          <dl class="facts">
            <dt>제공 기관</dt>
            <dd>{{ selected.publisher }}</dd>
            <template v-if="selected.version">
              <dt>시행·개정 정보</dt>
              <dd>{{ selected.version }}</dd>
            </template>
            <dt>수집일</dt>
            <dd>{{ selected.retrieved_at }}</dd>
          </dl>
        </div>
        <ul v-if="selected.chunks.length" class="chunks">
          <li v-for="(chunk, index) in selected.chunks" :key="chunk.chunk_id">
            <details name="document-chunk">
              <summary>{{ chunkTitle(chunk, index) }}</summary>
              <div class="chunk-detail">
                <div class="chunk-content">
                  <template v-for="(block, blockIndex) in contentBlocks(chunk, index)" :key="blockIndex">
                    <component
                      :is="block.kind === 'steps' ? 'ol' : 'ul'"
                      v-if="'items' in block"
                      class="content-list"
                    >
                      <li v-for="(item, itemIndex) in block.items" :key="itemIndex">
                        <p v-for="(line, lineIndex) in item" :key="lineIndex">{{ line }}</p>
                      </li>
                    </component>
                    <h3 v-else-if="block.kind === 'heading'">{{ block.text }}</h3>
                    <p v-else :class="block.kind">{{ block.text }}</p>
                  </template>
                </div>
                <p class="chunk-id cell-muted">발췌문 ID <span class="mono">{{ chunk.chunk_id }}</span></p>
              </div>
            </details>
          </li>
        </ul>
        <p v-else class="panel-state">발췌문 없음</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.columns {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: var(--gap);
  align-items: start;
}

.doc-list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.doc-picker {
  display: none;
}

.doc-picker select {
  width: 100%;
}

@media (max-width: 900px) {
  .columns {
    grid-template-columns: minmax(0, 1fr);
  }

  .doc-list {
    display: none;
  }

  .doc-picker {
    display: block;
  }
}

.doc-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  padding: 10px var(--panel-padding);
  color: inherit;
  text-align: left;
  background: none;
  border: 0;
  border-bottom: 1px solid var(--border-soft);
  cursor: pointer;
}

.doc-item:hover {
  background: var(--hover-soft);
}

.doc-item.is-active {
  background: var(--accent-fill);
}

.doc-title {
  font-weight: 700;
}

.doc-head {
  flex-wrap: wrap;
}

.source-link {
  font-weight: 400;
}

.chunks {
  margin: 0;
  padding: 0;
  list-style: none;
}

.chunks > li {
  border-top: 1px solid var(--border-soft);
}

.chunks summary {
  padding: 10px var(--panel-padding);
  font-weight: 600;
  cursor: pointer;
}

.chunks summary:hover,
.chunks details[open] summary {
  background: var(--hover-soft);
}

.chunks summary::marker {
  color: var(--accent);
}

.chunk-detail {
  padding: 12px var(--panel-padding);
}

.chunk-content {
  max-width: 78ch;
  line-height: 1.75;
  overflow-wrap: anywhere;
}

.chunk-content p {
  margin: 0 0 6px;
}

.chunk-content h3 {
  margin: 16px 0 6px;
  font-size: 1em;
  font-weight: 700;
}

.content-list {
  margin: 6px 0 14px;
  padding-inline-start: 1.75em;
}

.content-list > li {
  padding-inline-start: 0.25em;
}

.content-list > li::marker {
  font-weight: 700;
  color: var(--accent);
}

.chunk-content .note {
  color: var(--text-secondary);
}

.chunk-content .clause {
  padding-inline-start: 1em;
}

.chunk-content .subclause {
  padding-inline-start: 2em;
}

.chunk-id {
  margin: 12px 0 0;
  overflow-wrap: anywhere;
}
</style>
