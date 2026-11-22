<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api, errorMessage, type GraphStructure } from '@/api'
import FlowGraph from '@/components/FlowGraph.vue'

const graph = ref<GraphStructure | null>(null)
const failure = ref('')

async function load() {
  failure.value = ''
  try {
    graph.value = await api.getGraph()
  } catch (error) {
    failure.value = errorMessage(error)
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <section class="panel">
      <header class="panel-head">
        LangGraph
        <span v-if="graph" class="tag">처리 단계 {{ graph.nodes.length - 2 }}개</span>
        <span v-if="graph" class="tag">분기 연결 {{ graph.edges.filter((edge) => edge.conditional).length }}개</span>
      </header>
      <FlowGraph v-if="graph" :graph="graph" />
      <div v-else-if="failure" class="panel-state is-failed row">
        {{ failure }}
        <button type="button" class="btn" @click="load">다시 불러오기</button>
      </div>
      <p v-else class="panel-state">불러오는 중</p>
    </section>
  </div>
</template>
