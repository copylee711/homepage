<script setup lang="ts">
import { defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { contentStatus, fetchJson, ready, reloadContent, startContent } from './content'
import BootScreen from './components/BootScreen.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import HeroSection from './components/HeroSection.vue'
import PortalGrid from './components/PortalGrid.vue'
import RepoSection from './components/RepoSection.vue'
import SiteFooter from './components/SiteFooter.vue'
import SiteHeader from './components/SiteHeader.vue'
import NoteSection from './components/NoteSection.vue'
import PostSection from './components/PostSection.vue'
import ScutSection from './components/ScutSection.vue'
import { startScut } from './scut'
const AdminPage = defineAsyncComponent(() => import('./components/AdminPage.vue'))
const AccountPage = defineAsyncComponent(() => import('./components/AccountPage.vue'))
// 小游戏代码较大，只在 /games 页面按需加载
const GamesPage = defineAsyncComponent(() => import('./games/GamesPage.vue'))
// 云盘与分享页按需加载；cloud 子域名的根路径就是云盘。
const DrivePage = defineAsyncComponent(() => import('./components/drive/DrivePage.vue'))
const SharePage = defineAsyncComponent(() => import('./components/drive/SharePage.vue'))
const onCloud = location.hostname.startsWith('cloud.')
// 协作文档：列表在主站 /docs，编辑页（需要 WebSocket）在云盘子域名的 /doc/<id> 与链接分享 /d/<token>。
const DocsList = defineAsyncComponent(() => import('./components/docs/DocsList.vue'))
const DocPage = defineAsyncComponent(() => import('./components/docs/DocPage.vue'))
const isDocPage = /^\/(doc|d)\/[A-Za-z0-9]+\/?$/.test(location.pathname)
const isDocs = location.pathname.replace(/\/$/, '') === '/docs'
// 团队：列表在主站 /teams，工作区在云盘子域名的 /t/<代号>（大文件上传不经过 CDN）。
const TeamsList = defineAsyncComponent(() => import('./components/teams/TeamsList.vue'))
const TeamPage = defineAsyncComponent(() => import('./components/teams/TeamPage.vue'))
const isTeamPage = /^\/t\/[a-z0-9]+\/?$/.test(location.pathname)
const isTeams = location.pathname.replace(/\/$/, '') === '/teams'
// 好友与私信：主站 /messages，轮询即可，不需要 WebSocket。
const MessagesPage = defineAsyncComponent(() => import('./components/messages/MessagesPage.vue'))
const PermissionsPage = defineAsyncComponent(() => import('./components/PermissionsPage.vue'))
const isPermissions = /^\/permissions?\/?$/.test(location.pathname)
const permissionsCsrf = ref('')
const permissionsError = ref('')
const isMessages = location.pathname.replace(/\/$/, '') === '/messages'
const local = /^(localhost|127\.|\[::1\])/.test(location.hostname)
if ((isDocPage || isTeamPage) && !onCloud && !local) location.replace(location.origin.replace(/\/\/(www\.)?/, '//cloud.') + location.pathname + location.search)
if ((isDocs || isTeams || isMessages) && onCloud) location.replace(location.origin.replace('//cloud.', '//') + location.pathname + location.search)
// 云盘子域名上的账户页直接回主站（登录 Cookie 两边共用），完成后再跳回来。
if (onCloud && /^\/account\/?$/.test(location.pathname)) {
  const params = new URLSearchParams(location.search)
  const back = params.get('next') ?? '/'
  params.set('next', /^\/(?!\/)/.test(back) ? location.origin + back : location.origin + '/')
  location.replace(`${location.origin.replace('//cloud.', '//')}/account?${params}`)
}
const isShare = /^\/s\/[A-Za-z0-9]+\/?$/.test(location.pathname)
const isDrive = !isShare && (/^\/drive(\/|$)/.test(location.pathname) || (onCloud && location.pathname === '/'))
const isAdmin = location.pathname === '/admin' || location.pathname.startsWith('/admin/')
const isScut = location.pathname.replace(/\/$/, '') === '/scut'
const isAccount = /^\/account(?:\/auth)?\/?$/.test(location.pathname)
const isDeadbreak = /^\/games\/deadbreak\/?$/.test(location.pathname)
const Deadbreak = defineAsyncComponent(() => import('./games/Deadbreak.vue'))
const isGames = /^\/games(\/|$)/.test(location.pathname)
const showBoot = ref(false)
let bootTimer: number | undefined
let stop: (() => void) | undefined
let stopScut: (() => void) | undefined
onMounted(async () => {
  if (isAdmin || isDeadbreak) return
  if (isPermissions) {
    try {
      const access = await fetchJson<{ redirect: string } | { csrf: string }>('/api/permissions/access' + location.search)
      if ('redirect' in access) { location.replace(access.redirect); return }
      permissionsCsrf.value = access.csrf
      if (location.pathname !== '/permissions') history.replaceState(null, '', '/permissions' + location.search)
    } catch {
      permissionsError.value = '暂时无法验证访问权限，请刷新重试。'
      return
    }
  }
  stop = startContent()
  if (!ready.value) bootTimer = window.setTimeout(() => { showBoot.value = true }, 180)
  if (isScut || (location.pathname === '/' && !onCloud)) stopScut = startScut()
})
onBeforeUnmount(() => { clearTimeout(bootTimer); stop?.(); stopScut?.() })

// 从其他页面打开 /#projects 等地址时，浏览器加载瞬间目标尚未渲染，原生锚点跳转会落空。
// 内容就绪后再定位；之后 1.5 秒内上方区块异步加载导致的高度变化会继续校正，用户一旦滚动即停止。
watch(ready, async value => {
  if (value) clearTimeout(bootTimer)
  const id = decodeURIComponent(location.hash.slice(1))
  if (!value || !id || isAdmin || isPermissions || isScut || isAccount || isGames || isDrive || isShare || isDocPage || isDocs || isTeamPage || isTeams || isMessages) return
  await nextTick()
  const target = document.getElementById(id)
  if (!target) return
  const align = () => target.scrollIntoView({ behavior: 'instant', block: 'start' })
  align()
  const observer = new ResizeObserver(align)
  observer.observe(document.body)
  const release = () => {
    observer.disconnect()
    for (const event of ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const) removeEventListener(event, release)
  }
  for (const event of ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const) addEventListener(event, release, { passive: true })
  setTimeout(release, 1500)
})
</script>

<template>
  <Deadbreak v-if="isDeadbreak" />
  <AdminPage v-else-if="isAdmin" />
  <p v-else-if="isPermissions && !permissionsCsrf && permissionsError" class="container access-error" role="alert">{{ permissionsError }} <a href="/">返回主页</a></p>
  <template v-else-if="ready && isDocPage">
    <DocPage />
  </template>
  <template v-else-if="ready && isTeamPage">
    <TeamPage />
    <SiteFooter class="drive-footer" />
  </template>
  <template v-else-if="ready && (isDrive || isShare)">
    <DrivePage v-if="isDrive" />
    <SharePage v-else />
    <SiteFooter :class="{ 'drive-footer': isDrive }" />
  </template>
  <template v-else-if="ready && (!isPermissions || permissionsCsrf)">
  <SiteHeader />
  <p v-if="contentStatus.stale" class="content-banner" role="status">暂时无法检查更新，正在显示已加载的内容。<button @click="reloadContent">重试</button></p>
  <main :class="{ 'route-content': isAccount || isGames || isScut }" :id="isPermissions || isScut || isAccount || isGames || isDocs || isTeams || isMessages ? 'top' : undefined">
    <ScutSection v-if="isScut" full />
    <PermissionsPage v-else-if="isPermissions" :csrf="permissionsCsrf" />
    <AccountPage v-else-if="isAccount" />
    <GamesPage v-else-if="isGames" />
    <div v-else-if="isDocs" class="container docs-page"><DocsList /></div>
    <div v-else-if="isTeams" class="container docs-page"><TeamsList /></div>
    <div v-else-if="isMessages" class="container docs-page messages-page"><MessagesPage /></div>
    <template v-else>
    <HeroSection />
    <PortalGrid />
    <ScutSection />
    <RepoSection />
    <NoteSection />
    <PostSection />
    </template>
  </main>
  <SiteFooter />
  </template>
  <Transition name="boot"><BootScreen v-if="!ready && (showBoot || !!contentStatus.error)" /></Transition>
  <ConfirmDialog />
</template>

<style scoped>
.route-content { min-height:70vh; }
.access-error { margin-top:32px; }
.access-error a { color:var(--accent); }
.content-banner button { color:var(--accent); border:0; background:none; cursor:pointer; font:inherit; }
/* 快速跳转不显示加载层，慢连接加载完成后立即允许交互。 */
.boot-leave-active { pointer-events:none; transition:opacity .16s ease-out; }
.boot-leave-to { opacity:0; }
.docs-page { padding-top:calc(var(--header-h) + 40px); padding-bottom:80px; min-height:70vh; }
.messages-page { padding-bottom:48px; }
@media (max-width:760px) { .messages-page { padding-top:calc(var(--header-h) + 16px); padding-bottom:16px; min-height:0; } }
.content-banner { position:fixed; top:64px; z-index:11; width:100%; padding:8px 24px; margin:0; background:var(--surface); border-bottom:1px solid var(--line); font-size:13px; }
.content-banner button { margin:0 0 0 12px; }
</style>
