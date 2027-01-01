<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { account, accountApi, loadAccount } from '../account'
import DeadbreakAuth from './DeadbreakAuth.vue'
import { loadBoard } from './api'

import { useDeadbreakSave } from './deadbreakSave'

const progress = useDeadbreakSave()
const { choice, notice } = progress
const ready = ref(false)
const loading = ref(true)
const boards = { main: 'deadbreak', defense: 'deadbreak-defense', daily: 'deadbreak-daily' } as const
type Mode = keyof typeof boards

const auth = ref<{ settlement: boolean; resolve: (ok: boolean) => void }>()
async function finish(ok: boolean) {
  if (ok) await progress.connect()
  auth.value?.resolve(ok)
  auth.value = undefined
}

// 登录凭据和 CSRF 只在主站处理。
const bridge = {
  signedIn: () => !!account.value,
  loadProgress: progress.load,
  saveProgress: progress.save,
  async login(settlement = false) {
    await loadAccount()
    if (account.value) { await progress.connect(); return true }
    if (auth.value) return false
    return new Promise<boolean>(resolve => { auth.value = { settlement, resolve } })
  },
  async scores(mode: Mode) {
    const { items, me } = await loadBoard(boards[mode])
    if (me && me.rank > items.length) items.push({ ...me, name: '我', avatar: '', me: true })
    return items.map(row => ({
      rank: row.rank, name: row.name, score: row.best, sector: row.detail, me: !!row.me, build: null,
    }))
  },
  async submit(mode: Mode, data: { score: number; floor: number; duration: number; day: number }) {
    await accountApi('/games/' + boards[mode], 'POST', data)
    const board = await loadBoard(boards[mode]).catch(() => null)
    return board?.me?.rank ?? 0
  },
}
const host = window as Window & { deadbreak?: typeof bridge }
host.deadbreak = bridge
window.addEventListener('online', progress.flush)
onBeforeUnmount(() => {
  window.removeEventListener('online', progress.flush)
  finish(false)
  delete host.deadbreak
})
void loadAccount().then(progress.connect).finally(() => { ready.value = true })

document.title = '绝境突围'
</script>

<template>
  <main class="deadbreak-player">
    <span v-if="loading" class="loading" role="status">正在加载绝境突围…</span>
    <iframe v-if="ready" :inert="!!auth || !!choice" @load="loading = false" title="绝境突围" src="/deadbreak/index.html" allowfullscreen allow="fullscreen; autoplay; clipboard-write; web-share" />
    <div v-if="choice" class="choose" role="dialog" aria-label="选择游戏进度">
      <h2>选择要继续的进度</h2>
      <p>两份存档不会叠加。选择后，账号会同步这份进度。</p>
      <button @click="choice.select(false)">使用云端进度<small>{{ choice.cloud }}</small></button>
      <button @click="choice.select(true)">使用本机进度<small>{{ choice.local }}</small></button>
    </div>
    <button v-if="notice" class="notice" @click="progress.flush">{{ notice }}</button>
    <DeadbreakAuth v-if="auth && !choice" :settlement="auth.settlement" @finish="finish" />
  </main>
</template>

<style scoped>
:global(html:has(.deadbreak-player)) { scrollbar-gutter:auto; overflow:hidden; }
.loading { position:absolute; top:48%; pointer-events:none; }
.deadbreak-player { position:fixed; inset:0; display:flex; flex-direction:column; align-items:center; background:#0d1618; color:#b7cacb; }
iframe { width:100%; height:100%; border:0; }
.choose { position:absolute; inset:0; margin:auto; width:min(92%,400px); height:fit-content; max-height:96%; overflow:auto; background:#17252a; border-top:4px solid #ff7a1f; padding:20px; color:#f2efe4; box-shadow:0 0 0 100vmax #050c0fe6 }
.choose button,.notice { background:#22343a; padding:12px; color:#5ff5dc; font-weight:bold; cursor:pointer }
.choose button { width:100%; margin-top:12px; text-align:left; border-left:3px solid #5ff5dc }
.choose small { display:block; color:#f2efe4; margin-top:4px }
.notice { position:absolute; top:12%; max-width:90%; color:#ffb347; font-size:13px }
</style>
