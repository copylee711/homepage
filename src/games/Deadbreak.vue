<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { account, accountApi, loadAccount } from '../account'
import DeadbreakAuth from './DeadbreakAuth.vue'
import { loadBoard } from './api'

import { useDeadbreakSave } from './deadbreakSave'

const progress = useDeadbreakSave()
const { notice } = progress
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
    <iframe v-if="ready" :inert="!!auth" @load="loading = false" title="绝境突围" src="/deadbreak/index.html" allowfullscreen allow="fullscreen; autoplay; clipboard-write; web-share" />
    <button v-if="notice" class="notice" @click="progress.flush">{{ notice }}</button>
    <DeadbreakAuth v-if="auth" :settlement="auth.settlement" @finish="finish" />
  </main>
</template>

<style scoped>
:global(html:has(.deadbreak-player)) { scrollbar-gutter:auto; overflow:hidden; }
.loading { position:absolute; top:48%; pointer-events:none; }
.deadbreak-player { position:fixed; inset:0; display:flex; flex-direction:column; align-items:center; background:#0d1618; color:#b7cacb; }
iframe { width:100%; height:100%; border:0; }
.notice { background:#22343a; padding:12px; color:#5ff5dc; font-weight:bold; cursor:pointer }
.notice { position:absolute; top:12%; max-width:90%; color:#ffb347; font-size:13px }
</style>
