<script setup lang="ts">
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { type Edge, Handle, MarkerType, type Node, Position, VueFlow } from '@vue-flow/core'
import { computed } from 'vue'

import type { GraphStructure } from '@/api'
import { nodeLabel, ROUTE_LABELS } from '@/labels'

const props = defineProps<{
  graph: GraphStructure
  /** 실행된 Node 순서. 실행된 Node와 그 사이의 Edge를 강조한다. */
  path?: string[]
  /** 지금 실행 중이거나 멈춰 있는 Node. */
  current?: string | null
}>()

type Column = 'left' | 'main' | 'right'
type Cell = [Column, number]

// 업무 흐름이 위에서 아래로 읽히도록 직접 배치한다. 자동 배치는 되돌아오는 Edge가 많아 엉킨다.
// 가운데 열은 기본 흐름, 오른쪽 열은 되돌아오는 단계, 왼쪽 열은 보류로 이어지는 추가 질문과 보류 종료다.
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
// 행 사이 간격(36px)은 가운데 열 Edge의 라벨 위아래로 선과 화살표가 보이도록 잡는다.
const ROW = 80
const NODE_HEIGHT = 44
// Edge가 Node에서 꺾이기 전까지 곧게 나가는 길이. 행 사이 간격의 절반보다 짧아야 Edge가 되돌아 꺾이지 않는다.
const BEND_OFFSET = 12

// fitView는 그래프 둘레에 10% 여백을 둔다. 이 높이면 확대 1배로 들어간다.
const LAST_ROW = Math.max(...Object.values(LAYOUT).map(([, row]) => row))
const HEIGHT = Math.ceil((LAST_ROW * ROW + NODE_HEIGHT) * 1.1) + 8

// 도착 Node 이름이 분기 뜻을 그대로 말하는 라벨은 생략한다(보류 → 보류 종료, 정보 확인 → 필수 정보 확인).
const IMPLIED_LABELS = new Set(['hold', 'check_info'])

/**
 * Edge가 Node의 어느 면으로 나가고 들어올지 정한다. 같은 열은 아래에서 위로 잇고, 옆 열과는 옆면끼리 잇는다.
 * 옆면은 나가는 쪽과 들어오는 쪽의 높이가 달라, 두 Node를 오가는 Edge가 겹치지 않는다.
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
      // 라벨이 다른 Edge의 선에 가리지 않도록 라벨 있는 Edge를 위에 그린다.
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
/* vue-flow가 그리는 요소라 scoped로는 닿지 않는다. .flow-graph 아래로 범위를 묶는다. */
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

/* 연결점은 Edge를 잇는 데만 쓴다. 사용자가 Edge를 만들 수 없으므로 감춘다. */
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

/* 보류 Edge는 여러 Node에서 한 줄로 모인다. 점선이 겹쳐 어지럽지 않게 옅은 실선으로 그린다. */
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
