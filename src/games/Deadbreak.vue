<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { account, accountApi, accountChecked, loadAccount } from '../account'
import { loadBoard } from './api'

const loading = ref(true)
const boards = { main: 'deadbreak', defense: 'deadbreak-defense', daily: 'deadbreak-daily' } as const
type Mode = keyof typeof boards

// 同源游戏只调用成绩接口，站点负责会话和 CSRF。
const bridge = {
  signedIn: () => !!account.value,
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
onBeforeUnmount(() => { delete host.deadbreak })
void loadAccount()
document.title = '绝境突围 · Copy Lee'
</script>

<template>
  <main class="deadbreak-player">
    <div class="toolbar">
      <a href="/games">← 全部游戏</a>
      <span v-if="account">成绩同步 · 本机存档</span>
      <a v-else-if="accountChecked" href="/account?next=/games/deadbreak">登录上榜 ↗</a>
    </div>
    <span v-if="loading" class="loading" role="status">正在加载绝境突围…</span>
    <iframe @load="loading = false" title="绝境突围" src="/deadbreak/index.html" allow="autoplay; clipboard-write; web-share" />
  </main>
</template>

<style scoped>
:global(html:has(.deadbreak-player)) { scrollbar-gutter:auto; overflow:hidden; }
.loading { position:absolute; top:48%; pointer-events:none; }
.deadbreak-player { position:fixed; inset:0; display:flex; flex-direction:column; align-items:center; background:#0d1618; color:#b7cacb; }
.toolbar, iframe { width:min(100%, 520px); }
.toolbar { display:flex; justify-content:space-between; align-items:center; font-size:13px; padding-right:14px; }
a { color:white; padding:11px 14px; }
a:hover { text-decoration:underline; }
iframe { flex:1; min-height:0; border:0; }
</style>
