<script setup lang="ts">
import FileIcon from '../FileIcon.vue'
import { kindOf } from '../drive/fileKinds'
import { ref } from 'vue'
import { teamsApi, type Team } from '../../teams'

const props = defineProps<{ team: Team }>()
const rows = ref<{ id: string; title: string; format: string }[]>([])
const busy = ref(false)
const error = ref('')

async function open(format?: string) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const path = `/${props.team.id}/office`
    if (format) {
      const result = await teamsApi<{ id: string }>(path, 'POST', { format })
      location.assign(`/office/${result.id}`)
    } else {
      rows.value = await teamsApi(path)
    }
  } catch {
    error.value = '暂时无法访问团队草稿，请重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <details @toggle="($event.target as HTMLDetailsElement).open && open()">
    <summary>Office 协作草稿</summary>
    <div class="actions" v-if="team.role !== 'view'">
      <button v-for="(label, format) in { docx: '文字', xlsx: '表格', pptx: '演示' }" :key="format"
              class="d-btn" type="button" :disabled="busy" @click="open(format)"><FileIcon :kind="kindOf('a.'+format)" />新建{{ label }}</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="busy">正在加载…</p>
    <p v-else-if="!rows.length">暂时没有协作草稿</p>
    <a v-for="row in rows" :key="row.id" :href="`/office/${row.id}`"><FileIcon :kind="kindOf('a.'+row.format)" />{{ row.title }}.{{ row.format }}</a>
  </details>
</template>

<style scoped>
details { flex: none; max-height: 30vh; overflow: auto; padding: 8px 16px; font-size: 14px; }
summary { cursor: pointer; }
.actions { display: flex; gap: 6px; margin: 8px 0; }
svg { width:20px; height:20px; flex:none; }
a { display: flex; align-items:center; gap:6px; padding: 5px; overflow-wrap: anywhere; }
</style>
