<script setup lang="ts">
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { type Edge, Handle, MarkerType, type Node, Position, VueFlow } from '@vue-flow/core'
import { computed } from 'vue'

import type { GraphStructure } from '@/api'
import { nodeLabel, ROUTE_LABELS } from '@/labels'

const props = defineProps<{
  graph: GraphStructure
  /** 실행 순서에 따라 거친 노드와 연결선을 강조한다. */
  path?: string[]
  /** 현재 실행 중이거나 중단된 노드. */
  current?: string | null
}>()

type Column = 'left' | 'main' | 'right'
type Cell = [Column, number]

// 기본 흐름은 가운데, 재검색과 재작성처럼 되돌아오는 분기는 오른쪽에 둔다.
// 추가 질문과 보류는 왼쪽에 배치한다.
const LAYOUT: Record<string, Cell> = {
  __start__: ['main', 0],
  check_urgency: ['main', 1],
  classify_case: ['main', 2],
  show_emergency_guidance: ['right', 2],
  check_required_info: ['main', 3],
  request_more_info: ['left', 3],
  lookup_police_api: ['main', 4],
  retrieve_guidance: ['main', 5],
  refine_search: ['right', 5],
  evaluate_evidence: ['main', 6],
  create_draft: ['main', 7],
  validate_report: ['main', 8],
  rewrite_draft: ['right', 8],
  human_review: ['main', 9],
  revise_report: ['right', 9],
  finalize_report: ['main', 10],
  hold_case: ['left', 10],
  __end__: ['main', 11],
}
const COLUMN_X: Record<Column, number> = { left: 0, main: 292, right: 584 }
// 행 사이에 연결선의 분기명과 화살표를 표시할 공간을 둔다.
const ROW = 80
const NODE_HEIGHT = 44
// 연결선의 꺾임 여백은 행 간격의 절반보다 작게 두어 선이 역방향으로 꺾이지 않도록 한다.
const BEND_OFFSET = 12

// 그래프의 높이에 fitView 여백을 포함한다.
const LAST_ROW = Math.max(...Object.values(LAYOUT).map(([, row]) => row))
const HEIGHT = Math.ceil((LAST_ROW * ROW + NODE_HEIGHT) * 1.1) + 8

// 도착 노드와 의미가 겹치는 분기명은 생략한다.
const IMPLIED_LABELS = new Set(['hold', 'check_info'])

/**
 * 출발·도착 노드의 열과 행에 따라 연결점을 고른다.
 * 양방향 연결은 들어오는 선과 나가는 선이 겹치지 않도록 서로 다른 연결점을 사용한다.
 */
function handlesFor(source: string, target: string): [string, string] {
  const [fromColumn, fromRow]: Cell = LAYOUT[source] ?? ['main', 0]
  const [toColumn, toRow]: Cell = LAYOUT[target] ?? ['main', 0]
  if (fromColumn === toColumn) return ['bottom-out', 'top-in']
  if (fromColumn === 'main' && toColumn === 'right') {
    if (toRow === fromRow) return ['right-out', 'left-in']
    return ['right-out', toRow > fromRow ? 'top-in' : 'bottom-in']
  }
  if (fromColumn === 'main') return ['left-out', 'right-in']
  if (toRow > fromRow) return ['bottom-out', fromColumn === 'right' ? 'top-in' : 'left-in']
  return fromColumn === 'right' ? ['left-out', 'right-in'] : ['right-out', 'left-in']
}

const visited = computed(() => new Set(props.path ?? []))

const traversed = computed(() => {
  const steps = ['__start__', ...(props.path ?? [])]
  const pairs = new Set<string>()
  for (let index = 1; index < steps.length; index += 1) pairs.add(`${steps[index - 1]}>${steps[index]}`)
  return pairs
})

const nodes = computed<Node[]>(() =>
  props.graph.nodes.map((id) => {
    const [column, row]: Cell = LAYOUT[id] ?? ['right', LAST_ROW + 1]
    const classes = ['flow-node']
    if (visited.value.has(id)) classes.push('is-visited')
    if (props.current === id) classes.push('is-current')
    return {
      id,
      type: 'step',
      position: { x: COLUMN_X[column], y: row * ROW },
      data: { label: nodeLabel(id) },
      class: classes.join(' '),
    }
  }),
)

const edges = computed<Edge[]>(() =>
  props.graph.edges.map((edge) => {
    const id = `${edge.source}>${edge.target}`
    const isTraversed = traversed.value.has(id)
    const isHold = edge.target === 'hold_case'
    const label = edge.label && !IMPLIED_LABELS.has(edge.label) ? (ROUTE_LABELS[edge.label] ?? edge.label) : undefined
    const classes = []
    if (edge.conditional) classes.push('is-conditional')
    if (isHold) classes.push('is-hold')
    if (isTraversed) classes.push('is-traversed')
    const [sourceHandle, targetHandle] = handlesFor(edge.source, edge.target)
    return {
      id,
      source: edge.source,
      target: edge.target,
      sourceHandle,
      targetHandle,
      type: 'smoothstep',
      pathOptions: { offset: BEND_OFFSET },
      label,
      labelBgPadding: [4, 1] as [number, number],
      labelBgBorderRadius: 3,
      // 분기명이 다른 연결선에 가리지 않도록 위에 그린다.
      zIndex: label ? 2 : isTraversed ? 1 : 0,
      class: classes.join(' '),
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: isTraversed ? '#007d7b' : isHold ? '#b8c3c0' : '#98a2ae',
      },
    }
  }),
)
</script>

<template>
  <div class="flow-graph" :style="{ height: `${HEIGHT}px` }">
    <VueFlow
      :nodes="nodes"
      :edges="edges"
      :nodes-draggable="false"
      :nodes-connectable="false"
      :elements-selectable="false"
      :fit-view-on-init="true"
      :min-zoom="0.3"
      :max-zoom="1.5"
    >
      <template #node-step="{ data }">
        <Handle id="top-in" type="target" :position="Position.Top" />
        <Handle id="bottom-out" type="source" :position="Position.Bottom" />
        <Handle id="bottom-in" type="target" :position="Position.Bottom" />
        <Handle id="left-in" type="target" :position="Position.Left" :style="{ top: '25%' }" />
        <Handle id="left-out" type="source" :position="Position.Left" :style="{ top: '75%' }" />
        <Handle id="right-out" type="source" :position="Position.Right" :style="{ top: '25%' }" />
        <Handle id="right-in" type="target" :position="Position.Right" :style="{ top: '75%' }" />
        {{ data.label }}
      </template>
      <Background :gap="18" />
      <Controls :show-interactive="false" />
    </VueFlow>
  </div>
</template>

<style>
/* Vue Flow가 생성하는 요소에는 .flow-graph 범위에서 스타일을 적용한다. */
.flow-graph .vue-flow__node.flow-node {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 172px;
  height: 44px;
  padding: 0 10px;
  color: var(--text-primary);
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius);
  font-size: 13px;
  text-align: center;
}

.flow-graph .vue-flow__node.flow-node.is-visited {
  background: var(--accent-fill);
  border-color: var(--accent-fill-active);
  font-weight: 700;
}

.flow-graph .vue-flow__node.flow-node.is-current {
  border: 2px solid var(--accent);
  box-shadow: 0 0 0 4px color-mix(in srgb, var(--accent) 18%, transparent);
}

/* 연결 편집을 제공하지 않으므로 연결점은 숨긴다. */
.flow-graph .vue-flow__handle {
  opacity: 0;
  pointer-events: none;
}

.flow-graph .vue-flow__edge .vue-flow__edge-path {
  stroke: #98a2ae;
}

.flow-graph .vue-flow__edge.is-conditional .vue-flow__edge-path {
  stroke-dasharray: 5 4;
}

/* 보류로 이어지는 연결선은 여러 노드에서 합류하므로 옅은 실선으로 표시한다. */
.flow-graph .vue-flow__edge.is-hold .vue-flow__edge-path {
  stroke: var(--border-color);
  stroke-dasharray: none;
}

.flow-graph .vue-flow__edge.is-traversed .vue-flow__edge-path {
  stroke: var(--accent);
  stroke-width: 2.2;
  stroke-dasharray: none;
}

.flow-graph .vue-flow__edge-text {
  font-size: 11.5px;
  fill: var(--text-secondary);
}

.flow-graph .vue-flow__edge-textbg {
  fill: var(--bg-card);
}
</style>
