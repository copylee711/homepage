<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { contentStatus, fetchJson, ready, reloadContent, startContent } from './content'
import { account, accountChecked, dashboard, loadAccount } from './account'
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
import ReadingPage from './components/ReadingPage.vue'
import { route, views, navigating, startNavigation, restoreScroll } from './navigation'
import { startScut } from './scut'
const path = computed(() => route.value.url.pathname.replace(/\/$/, ''))
const reading = computed(() => route.value.reading)
const pageKey = computed(() => route.value.url.pathname + route.value.url.search)
const AdminPage = defineAsyncComponent(() => import('./components/AdminPage.vue'))
const AccountPage = defineAsyncComponent(views.account)
// 小游戏代码较大，只在 /games 页面按需加载
const GamesPage = defineAsyncComponent(views.games)
// 云盘与分享页按需加载；cloud 子域名的根路径就是云盘。
const DrivePage = defineAsyncComponent(() => import('./components/drive/DrivePage.vue'))
const SharePage = defineAsyncComponent(() => import('./components/drive/SharePage.vue'))
const onCloud = location.hostname.startsWith('cloud.')
// 协作文档：列表在主站 /docs，编辑页（需要 WebSocket）在云盘子域名的 /doc/<id> 与链接分享 /d/<token>。
const DocsList = defineAsyncComponent(views.docs)
const DocPage = defineAsyncComponent(() => import('./components/docs/DocPage.vue'))
const isDocPage = /^\/(doc|d)\/[A-Za-z0-9]+\/?$/.test(location.pathname)
const isDocs = computed(() => path.value === '/docs')
// 团队：列表在主站 /teams，工作区在云盘子域名的 /t/<代号>（大文件上传不经过 CDN）。
const TeamsList = defineAsyncComponent(views.teams)
const TeamPage = defineAsyncComponent(() => import('./components/teams/TeamPage.vue'))
const isTeamPage = /^\/t\/[a-z0-9]+\/?$/.test(location.pathname)
const isTeams = computed(() => path.value === '/teams')
// 好友与私信：主站 /messages，轮询即可，不需要 WebSocket。
const MessagesPage = defineAsyncComponent(views.messages)
const PermissionsPage = defineAsyncComponent(() => import('./components/PermissionsPage.vue'))
const isPermissions = /^\/permissions?\/?$/.test(location.pathname)
const permissionsCsrf = ref('')
const permissionsError = ref('')
const isMessages = computed(() => path.value === '/messages')
const local = /^(localhost|127\.|\[::1\])/.test(location.hostname)
if ((isDocPage || isTeamPage) && !onCloud && !local) location.replace(location.origin.replace(/\/\/(www\.)?/, '//cloud.') + location.pathname + location.search)
if ((isDocs.value || isTeams.value || isMessages.value) && onCloud) location.replace(location.origin.replace('//cloud.', '//') + location.pathname + location.search)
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
const isScut = computed(() => path.value === '/scut')
const isAccount = computed(() => path.value === '/account' || path.value === '/account/auth')
const isDeadbreak = /^\/games\/deadbreak\/?$/.test(location.pathname)
const Deadbreak = defineAsyncComponent(() => import('./games/Deadbreak.vue'))
const isGames = computed(() => path.value === '/games' || path.value.startsWith('/games/'))
const Dashboard = defineAsyncComponent(() => import('./components/Dashboard.vue'))
const rootVisit = computed(() => !onCloud && !path.value && !route.value.url.hash && !route.value.url.search)
const workspacePath = computed(() => !onCloud && ['/dashboard', '/docs', '/teams', '/messages'].includes(path.value))
const checking = computed(() => !accountChecked.value && (workspacePath.value || rootVisit.value))
const workspace = computed(() => !!account.value && (workspacePath.value || (rootVisit.value && dashboard.value.enabled !== false)))
watch([accountChecked, path, account], () => {
  if (accountChecked.value && path.value === '/dashboard' && !account.value) location.replace('/account?next=/dashboard')
}, { immediate: true })
watch([workspace, pageKey], () => {
  if (workspace.value && !path.value) document.title = '工作台 · Copy Lee'
}, { flush: 'post' })
const showBoot = ref(false)
let bootTimer: number | undefined
let stop: (() => void) | undefined
let stopNavigation: (() => void) | undefined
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
  if (workspacePath.value || rootVisit.value) void loadAccount()
  stop = startContent()
  stopNavigation = startNavigation()
  if (!ready.value && !reading.value) bootTimer = window.setTimeout(() => { showBoot.value = true }, 180)
  if (reading.value && location.hash) restoreScroll(location.hash)
  if (isScut.value) document.title = 'SCUT · Copy Lee'
})
onBeforeUnmount(() => { clearTimeout(bootTimer); stopNavigation?.(); stop?.(); stopScut?.() })

watch(() => !onCloud && !workspace.value && !checking.value && (isScut.value || path.value === ''), needed => {
  stopScut?.()
  stopScut = needed ? startScut() : undefined
}, { immediate: true })
watch(ready, async value => {
  if (!value) return
  clearTimeout(bootTimer)
  if (!path.value && !onCloud && location.hash) {
    await nextTick()
    restoreScroll(location.hash)
  }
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
  <Dashboard v-else-if="ready && workspace && account" :key="account.id" :user="account">
    <component :is="route.view ?? DocsList" v-if="isDocs" :key="pageKey" />
    <component :is="route.view ?? TeamsList" v-else-if="isTeams" :key="pageKey" />
    <component :is="route.view ?? MessagesPage" v-else-if="isMessages" :key="pageKey" />
  </Dashboard>
  <template v-else-if="checking || path === '/dashboard'" />
  <template v-else-if="reading || (ready && (!isPermissions || permissionsCsrf))">
    <SiteHeader :reading-site="reading" />
    <div v-if="navigating" class="route-progress" role="progressbar" aria-label="正在打开页面" />
    <ReadingPage v-if="reading" :key="pageKey" :page="reading" />
    <template v-else>
      <p v-if="contentStatus.stale" class="content-banner" role="status">暂时无法检查更新，正在显示已加载的内容。<button @click="reloadContent">重试</button></p>
      <main :key="pageKey" :class="{ 'route-content': isAccount || isGames || isScut }" :id="isPermissions || isScut || isAccount || isGames || isDocs || isTeams || isMessages ? 'top' : undefined">
        <ScutSection v-if="isScut" full />
        <PermissionsPage v-else-if="isPermissions" :csrf="permissionsCsrf" />
        <component :is="route.view ?? AccountPage" v-else-if="isAccount" />
        <component :is="route.view ?? GamesPage" v-else-if="isGames" />
        <div v-else-if="isDocs" class="container docs-page"><component :is="route.view ?? DocsList" /></div>
        <div v-else-if="isTeams" class="container docs-page"><component :is="route.view ?? TeamsList" /></div>
        <div v-else-if="isMessages" class="container docs-page messages-page"><component :is="route.view ?? MessagesPage" /></div>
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
  </template>
  <Transition name="boot"><BootScreen v-if="!reading && (!ready || checking) && (showBoot || !!contentStatus.error)" /></Transition>
  <ConfirmDialog />
</template>

<style scoped>
.route-progress { position:fixed; top:var(--header-h); left:0; z-index:11; width:100%; height:2px; background:var(--accent); transform-origin:left; animation:route-load 2.4s var(--ease) .12s both; pointer-events:none; }
@keyframes route-load { from { transform:scaleX(0); } to { transform:scaleX(.92); } }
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
