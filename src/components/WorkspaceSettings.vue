<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { accountApi, dashboard, features, saveDashboard, saving } from '../account'
import { confirmDialog } from '../composables/useConfirm'

type Browser = { id: string; current: boolean; agent: string; expires: number }
const browsers = ref<Browser[]>()
const error = ref('')
async function update(enabled: boolean) {
  error.value = ''
  try { await saveDashboard({ enabled }) }
  catch { error.value = '首页设置保存失败，请重试。' }
}
async function load() {
  if (!features.value.admin) return
  try { browsers.value = await accountApi<Browser[]>('/browsers') }
  catch { error.value = '无法读取受信任的浏览器。' }
}
async function revoke(id: string) {
  if (!await confirmDialog({ title: '撤销浏览器信任？', message: '关联的后台会话将退出，下次访问需要重新验证。', confirmText: '撤销', danger: true })) return
  try { await accountApi('/browsers/' + id, 'DELETE'); await load() }
  catch { error.value = '撤销失败，请重试。' }
}
onMounted(load)
</script>

<template>
  <section>
    <h3>工作台</h3>
    <label><input :key="error" type="checkbox" :checked="dashboard.enabled !== false" :disabled="saving" @change="update(($event.target as HTMLInputElement).checked)"> 登录后默认打开 Dashboard</label>
    <a href="/dashboard">进入工作台 →</a>
    <template v-if="features.admin">
      <h3>受信任的浏览器</h3>
      <p v-if="!browsers?.length">在后台登录时可选择信任此浏览器，最长 30 天。退出主站会结束本次信任。</p>
      <div v-for="entry in browsers" :key="entry.id">
        <strong>{{ entry.current ? '当前浏览器' : '其他浏览器' }} · {{ new Date(entry.expires * 1000).toLocaleDateString() }} 到期</strong>
        <p>{{ entry.agent }}</p><button type="button" @click="revoke(entry.id)">撤销信任</button>
      </div>
      <button v-if="browsers?.length" type="button" @click="revoke('all')">撤销所有信任</button>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
section { display:grid; gap:14px; }
label { display:flex; gap:8px; align-items:center; }
input { width:18px; height:18px; accent-color:var(--accent); }
p { overflow-wrap:anywhere; color:var(--muted); font-size:13px; }
button,a { color:var(--accent); background:none; border:none; cursor:pointer; justify-self:start; font:inherit; padding:0; }
</style>
