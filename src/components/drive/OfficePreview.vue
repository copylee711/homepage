<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { downloadUrl, type DriveEntry } from '../../drive'
import DriveDialog from './DriveDialog.vue'

export interface PreviewSheet {
  name: string
  width: number
  rows: [number, Record<number, string>][]
}

const props = defineProps<{ entry: DriveEntry; sheets: PreviewSheet[] }>()
defineEmits<{ close: [] }>()
const slides = /\.pptx$/i.test(props.entry.name)
const index = ref(0)
const query = ref('')
const page = ref(0)
const viewport = ref<HTMLElement>()
const sheet = computed(() => props.sheets[index.value]!)
const rows = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return keyword ? sheet.value.rows.filter(([, cells]) =>
    Object.values(cells).some(value => value.toLowerCase().includes(keyword))) : sheet.value.rows
})
const pageSize = computed(() => Math.min(100, Math.floor(4096 / Math.max(1, sheet.value.width))))
const pages = computed(() => Math.ceil(rows.value.length / pageSize.value))
const visible = computed(() => rows.value.slice(page.value * pageSize.value, (page.value + 1) * pageSize.value))
watch([index, query], () => { page.value = 0 })
watch([index, query, page], () => viewport.value?.scrollTo(0, 0))

function column(n: number): string {
  if (slides) return ['标题', '正文', '备注'][n - 1]!
  return (n > 26 ? column(Math.floor((n - 1) / 26)) : '') + String.fromCharCode(65 + (n - 1) % 26)
}
</script>

<template>
  <DriveDialog wide :title="entry.name" :eyebrow="slides ? '只读预览 · 仅显示文字和备注' : '只读预览 · 仅显示可见工作表的非空行和公式原文'" @close="$emit('close')">
    <div class="tools">
      <select v-if="sheets.length > 1" v-model="index" class="d-input" aria-label="工作表">
        <option v-for="(item, i) in sheets" :key="i" :value="i">{{ item.name }}</option>
      </select>
      <input v-model="query" class="d-input" type="search" :placeholder="slides ? '搜索幻灯片' : '搜索当前工作表'" aria-label="搜索预览内容">
      <a class="d-btn" :href="downloadUrl(entry.path)">下载原件</a>
    </div>
    <div ref="viewport" class="viewport" tabindex="0">
      <table v-if="visible.length">
        <thead><tr><th>{{ slides ? '页' : '行' }}</th><th v-for="n in sheet.width" :key="n">{{ column(n) }}</th></tr></thead>
        <tbody><tr v-for="[number, cells] in visible" :key="number">
          <th scope="row">{{ number }}</th><td v-for="n in sheet.width" :key="n">{{ cells[n] }}</td>
        </tr></tbody>
      </table>
      <p v-else>{{ query ? '没有匹配的内容' : '工作表为空' }}</p>
    </div>
    <div v-if="pages" class="tools">
      <span aria-live="polite">{{ rows.length }} {{ slides ? '页' : '行' }}</span>
      <button class="d-btn" :disabled="!page" @click="page--">上一页</button>
      {{ page + 1 }} / {{ pages }}
      <button class="d-btn" :disabled="page + 1 >= pages" @click="page++">下一页</button>
    </div>
  </DriveDialog>
</template>

<style scoped>
.tools { display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin-top:14px; font-size:13px; }
.tools span { margin-right:auto; }
.tools .d-input { width:auto; min-width:0; flex:1 1 130px; }
.viewport { max-height:52dvh; overflow:auto; overscroll-behavior:contain; margin-top:14px; border:1px solid var(--line); border-radius:8px; }
table { border-spacing:0; font-size:13px; width:max-content; min-width:100%; }
th, td { padding:7px 12px; border-right:1px solid var(--line); border-bottom:1px solid var(--line); }
td { max-width:min(48vw,380px); white-space:pre-wrap; overflow-wrap:anywhere; vertical-align:top; }
th { position:sticky; background:var(--bg-tint); color:var(--muted); }
thead th { top:0; z-index:1; }
th:first-child { left:0; }
thead th:first-child { z-index:2; }
p { padding:24px; text-align:center; }
</style>
