<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { accountApi } from '../account'
import { confirmDialog } from '../composables/useConfirm'

type Device = { id: string; name: string; platform: string; created_at: number; last_used: number }
const devices = ref<Device[]>()
const error = ref('')
const date = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium' })

async function load() {
  try { devices.value = (await accountApi<{ items: Device[] }>('/syncboard/devices')).items }
  catch (err) { error.value = err instanceof Error ? err.message : '读取失败' }
}
async function revoke(device: Device) {
  if (!await confirmDialog({ title: `让「${device.name}」退出登录？`, message: '这台设备将不能再使用在线中继，局域网内同步不受影响。', confirmText: '退出登录', danger: true })) return
  try {
    await accountApi('/syncboard/devices/revoke', 'POST', { id: device.id })
    devices.value = devices.value?.filter(d => d.id !== device.id)
  } catch (err) { error.value = err instanceof Error ? err.message : '操作失败' }
}
onMounted(load)
</script>

<template>
  <section v-if="error || devices?.length" class="devices">
    <h3>SyncBoard 设备</h3>
    <p>这些设备用你的账户登录了 SyncBoard 在线中继。修改密码后它们都需要重新登录。</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <ul>
      <li v-for="d in devices" :key="d.id">
        <div><strong>{{ d.name }}</strong><span>{{ d.platform === 'android' ? '手机' : '电脑' }} · 登录于 {{ date.format(d.created_at * 1000) }} · 最近使用 {{ date.format(d.last_used * 1000) }}</span></div>
        <button type="button" @click="revoke(d)">退出登录</button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.devices { margin-top:24px; padding:24px; border:1px solid var(--line); border-radius:var(--radius-sm); background:var(--surface); }
h3 { font-size:16px; }
p { margin-top:6px; color:var(--muted); font-size:13px; line-height:1.7; }
.error { color:#d15c5c; }
ul { list-style:none; margin:12px 0 0; padding:0; }
li { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:12px 0; border-top:1px solid var(--line); }
li div { display:flex; flex-direction:column; gap:4px; min-width:0; }
li strong { font-size:14px; overflow-wrap:anywhere; }
li span { color:var(--faint); font-size:12px; }
button { flex:none; padding:7px 14px; border:1px solid rgba(209,92,92,.5); border-radius:10px; background:var(--surface); color:#d15c5c; font:inherit; font-size:13px; cursor:pointer; }
</style>
