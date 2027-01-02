<script setup lang="ts">
import { computed } from 'vue'
import { kindIcons, type FileKind } from './drive/fileKinds'

const props = defineProps<{ kind: FileKind }>()
const badges: Partial<Record<FileKind, [string, string]>> = {
  doc: ['W', '#3b73df'], sheet: ['X', '#149165'], slides: ['P', '#e46d40'], pdf: ['PDF', '#ce5054'],
}
const badge = computed(() => badges[props.kind])
</script>

<template>
  <svg viewBox="0 0 24 24" aria-hidden="true" :class="kind">
    <path v-if="kind === 'folder'" fill="#efa82a" stroke="none" d="M0 5q0-2 2-2h7l3 3h10q2 0 2 2v11q0 2-2 2H2q-2 0-2-2Z" />
    <g v-else-if="badge" stroke="none">
      <path :fill="badge[1]" d="M2 3Q2 0 5 0H15L22 7V21Q22 24 19 24H5Q2 24 2 21Z" />
      <text x="12" y="16.6" text-anchor="middle" fill="white" font-family="Segoe UI, sans-serif" font-weight="700" :font-size="kind === 'pdf' ? 8.5 : 12">{{ badge[0] }}</text>
    </g>
    <path v-else :d="kindIcons[kind]" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" />
  </svg>
</template>
