<script setup lang="ts">
import type { CaseStatus } from '@/api'
import { STATUS_LABELS, STATUS_TONES } from '@/labels'

defineProps<{ status: CaseStatus }>()
</script>

<template>
  <span class="tag" :class="`tone-${STATUS_TONES[status]}`">{{ STATUS_LABELS[status] ?? status }}</span>
</template>
