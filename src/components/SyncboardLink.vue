<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { accountApi } from '../account'

// A SyncBoard app (PC or phone) opened /account?device=<code> to sign in for the online relay.
const props = defineProps<{ code: string }>()
const emit = defineEmits<{ done: [] }>()
type Link = { code: string; name: string; platform: 'windows' | 'android'; expires_at: number }
const link = ref<Link>()
const state = ref<'loading' | 'ask' | 'approved' | 'denied' | 'error'>('loading')
const error = ref('')
const busy = ref(false)
const platformName = (p: string) => (p === 'android' ? '手机' : '电脑')

onMounted(async () => {
  try {
    link.value = await accountApi<Link>('/syncboard/link?code=' + encodeURIComponent(props.code))
    state.value = 'ask'
  } catch (err) {
    error.value = err instanceof Error ? err.message : '无法读取登录请求'
    state.value = 'error'
  }
})

async function decide(approve: boolean) {
  if (busy.value || !link.value) return
  busy.value = true; error.value = ''
  try {
    await accountApi('/syncboard/link', 'POST', { code: link.value.code, approve })
    state.value = approve ? 'approved' : 'denied'
  } catch (err) {
    error.value = err instanceof Error ? err.message : '操作失败'
  } finally { busy.value = false }
}

function close() {
  const params = new URLSearchParams(location.search)
  params.delete('device')
  history.replaceState(history.state, '', `${location.pathname}${params.size ? `?${params}` : ''}`)
  emit('done')
}
</script>

<template>
  <div class="link-card" role="region" aria-label="SyncBoard 登录">
    <h2>SyncBoard 登录</h2>
    <p v-if="state === 'loading'" role="status">正在读取登录请求…</p>
    <template v-else-if="state === 'ask' && link">
      <p>
        {{ platformName(link.platform) }}「<strong>{{ link.name }}</strong>」上的 SyncBoard 请求登录你的账户，用于在线中继：
        不在同一个局域网时，经 relay.copylee.cn 转发同步内容（内容端到端加密，服务器无法读取）。
      </p>
      <p class="code">请确认 SyncBoard 里显示的登录码是 <code>{{ link.code }}</code></p>
      <p v-if="error" class="note error" role="alert">{{ error }}</p>
      <div class="buttons">
        <button class="primary" type="button" :disabled="busy" @click="decide(true)">允许登录</button>
        <button type="button" :disabled="busy" @click="decide(false)">拒绝</button>
      </div>
      <p class="hint">不是你本人发起的？请点「拒绝」。已登录的设备可在「账户设置 → SyncBoard 设备」里随时退出。</p>
    </template>
    <template v-else-if="state === 'approved'">
      <p class="note ok" role="status">已允许。回到 SyncBoard，几秒内会自动完成登录。</p>
      <button type="button" @click="close">完成</button>
    </template>
    <template v-else-if="state === 'denied'">
      <p class="note" role="status">已拒绝这次登录。</p>
      <button type="button" @click="close">关闭</button>
    </template>
    <template v-else>
      <p class="note error" role="alert">{{ error }}</p>
      <button type="button" @click="close">关闭</button>
    </template>
  </div>
</template>

<style scoped>
.link-card { margin-bottom:24px; padding:24px; border:1px solid var(--accent); border-radius:var(--radius-sm); background:var(--surface); }
h2 { font-size:18px; }
p { margin-top:10px; color:var(--text-2); font-size:14px; line-height:1.7; }
.code code { padding:2px 8px; border-radius:6px; background:var(--bg-tint); color:var(--text); font:600 16px var(--font-mono); letter-spacing:.08em; }
.note { padding:10px 14px; border-radius:var(--radius-sm); }
.note.error { color:#d15c5c; background:rgba(209,92,92,.08); }
.note.ok { color:var(--accent); background:var(--accent-soft); }
.hint { color:var(--faint); font-size:12px; }
.buttons { display:flex; flex-wrap:wrap; gap:10px; }
button { margin-top:14px; padding:9px 18px; border:1px solid var(--line-strong); border-radius:10px; background:var(--surface); color:var(--text); font:inherit; font-size:14px; cursor:pointer; transition:border-color .25s,color .25s; }
button:hover:not(:disabled) { border-color:var(--accent); color:var(--accent); }
button:disabled { opacity:.5; cursor:default; }
.primary { border:0; background:var(--btn-bg); color:var(--btn-fg); }
.primary:hover:not(:disabled) { color:var(--btn-fg); }
</style>
