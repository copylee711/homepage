<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { dashboard, features, saveDashboard, saving, type AccountUser } from '../account'
import { teamsApi, type Team } from '../teams'
import { site } from '../content'
import { route } from '../navigation'
import { docUrl, docsApi, timeAgo, type DocItem } from '../docs'
import { driveApi, formatSize, type DriveListing, type DriveOverview } from '../drive'
import { unread, watchUnread, socialApi, type Conversation } from '../friends'
import { promptDialog } from '../composables/useConfirm'
import { kindOf, type FileKind } from './drive/fileKinds'
import FileIcon from './FileIcon.vue'
import ThemePicker from './ThemePicker.vue'
import LogoMark from './LogoMark.vue'

defineProps<{ user: AccountUser }>()
const paths = [
  'M4 3h12l4 4v14H4z M8 10h8M8 14h6',
  'M6 18a5 5 0 0 1 0-10 7 7 0 0 1 13 2 4 4 0 0 1-1 8z',
  'M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21a8 7 0 0 1 16 0M17 5q6 3 0 6M19 15l3 5',
  'M4 17h16l-2-3V9a6 6 0 0 0-12 0v5zM10 20q2 2 4 0',
  'M2 13l4-9h12l4 9v7H2zM2 13h6l2 3h4l2-3h6',
  'M2 5h20v14H2zM2 6l10 8L22 6',
  'M4 20l5-1L21 7l-4-4L5 15zM14 6l4 4',
  'M12 3l8 3v6q0 6-8 10-8-4-8-10V6zM9 12l2 2 4-5',
  'M3 3h18v18H3zM3 17l6-6 4 4 3-3 5 5M15 7h1',
  'M3 11l9-8 9 8v10H3z',
  'M5 3h14v18H5zM9 8h6M9 12h5',
  'M2 6l10-4 10 4v12l-10 4-10-4zM2 6l10 5 10-5M12 11v11',
  'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  'M12 2l3 6.5 7 .9-5.1 5 1.2 7-6.1-3.4-6.1 3.4 1.2-7-5.1-5 7-.9Z',
  'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
  'M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z',
  'M3 4h18v13H9l-6 4zM7 9h10M7 12h6',
  'M3 6h7l2 3h9v11H3z',
  'M3 4h7l2 2h9v14h-9l-2-2H3zM12 6v14',
  'M3 4h18v16H3zM3 9h18M9 9v11',
]
type Link = { id: string; name: string; url: string; icon: number }
type Entry = { id: string; name: string; url: string; kind: FileKind; at: number; location: string }
// Local development serves both apps on the same origin, with Cloud under /drive.
const cloud = computed(() => /^(localhost|127\.|\[::1\])/.test(location.hostname) ? '/drive' : site.value?.cloud || '/drive')
const officeLink = (id: string) => new URL('/office/' + id, new URL(cloud.value, location.href)).href
const teams = ref<Team[]>([])
const teamId = ref('')
const creating = ref(false)
const drafts = ref<Entry[]>([])
async function createDraft(format: string) {
  if (!teamId.value || creating.value) return
  creating.value = true
  try {
    const result = await teamsApi<{ id: string }>('/' + teamId.value + '/office', 'POST', { format })
    location.assign(officeLink(result.id))
  } catch {
    newDialog.value?.close()
    starError.value = '无法创建团队草稿，请检查编辑权限。'
  } finally {
    creating.value = false
  }
}
const path = computed(() => route.value.url.pathname.replace(/\/$/, '') || '/dashboard')
const page = computed(() => (path.value === '/dashboard' ? route.value.url.searchParams.get('view') : ''))
const manage = computed(() => features.value.admin && page.value === 'admin')
const shortLabels: Record<string, string> = {
  工作台概览: '概览', 我的文件: '文件', 站点管理: '管理', 协作文档: '文档', 团队空间: '团队', 消息中心: '消息',
}
const tabs = computed(() => [
  ['/dashboard', '工作台概览'],
  ['/dashboard?view=files', '我的文件'],
  ['/docs', '协作文档'],
  ['/teams', '团队空间'],
  ['/messages', '消息中心'],
  ...(features.value.admin ? [['/dashboard?view=admin', '站点管理']] : []),
])
const active = computed(() => path.value + (manage.value || page.value === 'files' ? '?view=' + page.value : ''))
const apps = computed<Link[]>(() => [
  { id: 'docs', name: '协作文档', url: '/docs', icon: 0 },
  ...(features.value.drive ? [{ id: 'drive', name: '个人云盘', url: cloud.value, icon: 1 }] : []),
  { id: 'teams', name: '团队空间', url: '/teams', icon: 2 },
  { id: 'scut', name: 'SCUT 通知', url: '/scut', icon: 3 },
  { id: 'messages', name: '好友消息', url: '/messages', icon: 16 },
  { id: 'notes', name: '学习笔记', url: '/notes', icon: 10 },
  ...(features.value.images ? [{ id: 'images', name: '我的图床', url: '/account?tab=storage', icon: 8 }] : []),
  { id: 'posts', name: '文章阅读', url: '/posts', icon: 18 },
  { id: 'bot', name: '我的 Bot', url: '/account?tab=bot', icon: 11 },
  { id: 'games', name: '小游戏', url: '/games', icon: 12 },
])
const tools = computed<Link[]>(() =>
  features.value.admin
    ? [
        { id: 'inbox', name: '收件箱', icon: 4 },
        { id: 'mail', name: '邮箱管理', icon: 5 },
        { id: 'posts', name: '文章管理', icon: 6 },
        { id: 'accounts', name: '用户与邮件', icon: 2 },
        { id: 'permissions', name: '权限控制台', icon: 7 },
        { id: 'storage', name: '图床图片', icon: 8 },
        { id: 'profile', name: '主页设置', icon: 9 },
        { id: 'notes', name: '笔记管理', icon: 10 },
        { id: 'repos', name: '仓库展示', icon: 11 },
        { id: 'portals', name: '入口卡片', icon: 12 },
      ].map((x) => ({
        ...x,
        url:
          x.id === 'mail'
            ? 'https://mail.copylee.cn/'
            : x.id === 'permissions'
              ? '/permissions'
              : '/admin?tab=' + x.id,
      }))
    : [],
)
function ordered(list: Link[], ids: string[] | undefined, n: number) {
  return ids ? ids.flatMap((id) => list.filter((x) => x.id === id)) : list.slice(0, n)
}
const pinned = computed(() => ordered(tools.value, dashboard.value.tools, 6))
const favorites = computed(() => ordered(apps.value, dashboard.value.apps, 4))
const onlyFavorites = ref(false)
const layout = ref<HTMLDialogElement>(),
  mode = ref<'apps' | 'tools'>('apps'),
  selected = ref<string[]>([])
const choices = computed(() => (mode.value === 'apps' ? apps.value : tools.value))
const saveError = ref('')
function customize(key: 'apps' | 'tools') {
  saveError.value = ''
  mode.value = key
  selected.value = (key === 'apps' ? favorites.value : pinned.value).map((x) => x.id)
  layout.value?.showModal()
}
function moveUp(id: string) {
  const i = selected.value.indexOf(id)
  if (i > 0) selected.value.splice(i - 1, 0, ...selected.value.splice(i, 1))
}
async function save() {
  try {
    await saveDashboard({ [mode.value]: selected.value })
    if (mode.value === 'apps') onlyFavorites.value = true
    layout.value?.close()
  } catch {
    saveError.value = '保存失败，请稍后重试。'
  }
}
const docs = ref<Entry[]>([]),
  drive = ref<Entry[]>([]),
  overview = ref<DriveOverview>(),
  chats = ref<Conversation[]>([])
const loading = ref(false),
  errors = ref<string[]>([]),
  canCreate = ref(false),
  office = computed(() => teams.value.length > 0)
const storage = computed(() => overview.value?.storage)
const count = computed(() => unread.value.unread + unread.value.requests)
const q = ref(''),
  focused = ref(false),
  search = ref<HTMLInputElement>(),
  results = ref<HTMLElement>()
const starred = ref(false),
  kind = ref(''),
  asc = ref(false),
  starError = ref(''),
  newDialog = ref<HTMLDialogElement>()
const stars = computed(() => dashboard.value.stars ?? [])
const allFiles = computed(() => [...docs.value, ...drive.value, ...drafts.value].sort((a, b) => b.at - a.at))
const files = computed(() => {
  const filtered = allFiles.value.filter(
    (x) => (!starred.value || stars.value.includes(x.id)) && (!kind.value || kind.value === x.kind),
  )
  return asc.value ? filtered.reverse() : filtered
})
const matches = computed(() =>
  [...apps.value, ...tools.value, ...allFiles.value]
    .filter((x) => x.name.toLowerCase().includes(q.value.trim().toLowerCase()))
    .slice(0, 15),
)
const types: Record<string, string> = {
  doc: '文档',
  sheet: '表格',
  slides: '演示',
  pdf: 'PDF',
  folder: '文件夹',
  image: '图片',
  text: '文本',
  video: '视频',
  audio: '音频',
  archive: '压缩包',
  file: '其他',
}
async function star(id: string) {
  starError.value = ''
  const next = stars.value.includes(id) ? stars.value.filter((x) => x !== id) : [...stars.value, id]
  if (next.length > 100) {
    starError.value = '最多可标记 100 个文件。'
    return
  }
  try {
    await saveDashboard({ stars: next })
  } catch {
    starError.value = '星标保存失败，请重试。'
  }
}
async function load() {
  if (loading.value) return
  loading.value = true
  errors.value = []
  const guard = (name: string, task: Promise<void>) =>
    task.catch(() => {
      errors.value.push(name)
    })
  const tasks = [
    guard(
      '团队草稿',
      teamsApi<{ teams: Team[] }>('').then(async (data) => {
        const available = data.teams.filter((team) => team.core_office)
        teams.value = available.filter((team) => team.role !== 'view')
        teamId.value = teams.value[0]?.id ?? ''
        const entries: Entry[] = []
        // Keep requests bounded for accounts with many teams.
        for (let i = 0; i < available.length; i += 3) {
          await Promise.all(
            available.slice(i, i + 3).map((team) =>
              guard(
                team.name,
                teamsApi<{ id: string; title: string; format: string; updated_at?: number }[]>(
                  '/' + team.id + '/office',
                ).then((rows) => {
                  for (const row of rows) {
                    entries.push({
                      id: 'office:' + row.id,
                      name: (row.title || '未命名') + '.' + row.format,
                      url: officeLink(row.id),
                      location: team.name + ' · 草稿',
                      at: row.updated_at ?? 0,
                      kind: kindOf('a.' + row.format),
                    })
                  }
                }),
              ),
            ),
          )
        }
        drafts.value = entries
      }),
    ),
    guard(
      '文档',
      docsApi<{ owned: DocItem[]; shared: DocItem[]; can_create: boolean }>('').then((data) => {
        canCreate.value = data.can_create
        docs.value = [...data.owned, ...data.shared].map((d) => ({
          id: 'doc:' + d.id,
          name: d.title,
          url: docUrl(d.id),
          at: d.updated_at,
          kind: 'doc',
          location: d.team?.name ?? (d.role === 'owner' ? '协作文档' : '与我共享'),
        }))
      }),
    ),
    guard(
      '消息',
      socialApi<{ items: Conversation[] }>('/messages/conversations').then((data) => {
        chats.value = data.items.filter((c) => c.last).slice(0, 3)
      }),
    ),
  ]
  if (features.value.drive) {
    tasks.push(
      guard(
        '用量',
        driveApi<DriveOverview>('').then((data) => {
          overview.value = data
        }),
      ),
    )
    if (features.value.terms)
      tasks.push(
        guard(
          '云盘',
          driveApi<DriveListing>('/list?path=/').then((data) => {
            drive.value = data.items.map((f) => {
              const url = new URL(cloud.value, location.href)
              url.searchParams.set(f.dir ? 'path' : 'open', f.path)
              return {
                id: 'cloud:' + f.path,
                name: f.name,
                url: url.href,
                at: f.mtime,
                kind: kindOf(f.name, f.dir),
                location: '个人云盘',
              }
            })
          }),
        ),
      )
  }
  await Promise.all(tasks)
  loading.value = false
}
async function createDoc() {
  newDialog.value?.close()
  const title = await promptDialog({
    title: '新建协作文档',
    value: '',
    input: { placeholder: '文档标题' },
    confirmText: '创建',
  })
  if (title === null) return
  try {
    location.href = docUrl((await docsApi<DocItem>('', 'POST', { title })).id)
  } catch {
    starError.value = '创建失败，请检查权限后重试。'
  }
}
function keydown(e: KeyboardEvent) {
  if (
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === 'k' &&
    !document.querySelector('dialog[open]') &&
    !(e.target as HTMLElement)?.isContentEditable
  ) {
    e.preventDefault()
    search.value?.focus()
    search.value?.select()
  }
}
function clear() {
  focused.value = false
  q.value = ''
}
let stop: (() => void) | undefined
onMounted(() => {
  void load()
  stop = watchUnread()
  window.addEventListener('keydown', keydown)
})
onBeforeUnmount(() => {
  stop?.()
  window.removeEventListener('keydown', keydown)
})
watch(
  () => route.value.url,
  () => {
    clear()
    if (path.value === '/dashboard') void load()
  },
)
</script>
<template>
  <div class="workspace">
    <header>
      <nav>
        <a class="brand" href="/dashboard"><LogoMark />Copy Lee</a><span class="sep"></span><b>工作台</b>
        <div
          class="search"
          @focusin="focused = true"
          @focusout="
            !($event.currentTarget as HTMLElement).contains($event.relatedTarget as Node) && (focused = false)
          "
          @keydown.esc="clear"
        >
          <svg class="line" viewBox="0 0 24 24"><path :d="paths[14]" /></svg>
          <input
            ref="search"
            type="search"
            v-model="q"
            aria-label="搜索工作台"
            placeholder="搜索应用、文件或管理工具"
            @input="focused = true"
            @keydown.enter.prevent="results?.querySelector('a')?.click()"
          />
          <kbd>Ctrl K</kbd>
          <div id="results" ref="results" v-if="focused && q.trim()">
            <a
              v-for="item in matches"
              :key="item.url"
              :href="item.url"
              :target="item.url === 'https://mail.copylee.cn/' ? '_blank' : undefined"
              rel="noopener noreferrer"
              @click="clear"
            >
              <FileIcon v-if="'kind' in item" :kind="item.kind" /><svg v-else class="line" viewBox="0 0 24 24">
                <path :d="paths[item.icon]" /></svg
              >{{ item.name }}</a
            >
            <p v-if="!matches.length">没有匹配的应用或文件</p>
          </div>
        </div>
        <a href="/#top" class="end">主站首页</a><ThemePicker /><a class="wide" href="/account?tab=settings">设置</a>
        <a href="/account" class="avatar" aria-label="我的账户"
          ><img v-if="user.avatar" :src="user.avatar" alt="" /><template v-else>{{
            user.name.slice(0, 1)
          }}</template></a
        >
      </nav>
      <div class="tabs">
        <a
          v-for="[href, name] in tabs"
          :key="href"
          :class="{ active: active === href }"
          :aria-current="active === href ? 'page' : undefined"
          :href="href"
        >
          <svg v-if="href === '/dashboard'" class="line" viewBox="0 0 24 24"><path :d="paths[12]" /></svg>
          <span class="long">{{ name }}</span><span class="short">{{ shortLabels[name] }}</span><span v-if="href === '/messages' && count" class="count">{{ count > 99 ? '99+' : count }}</span>
        </a>
        <a v-if="features.drive" :href="cloud">云盘 ↗</a>
      </div>
    </header>

    <main>
      <div v-if="path !== '/dashboard'" class="child"><slot /></div>
      <template v-else>
        <div v-if="errors.length" class="flex error" role="alert">
          {{ errors.join('、') }}加载失败<button @click="load">重试</button>
        </div>
        <div class="grid" :class="{ overview: !page }">
          <div>
            <article v-if="!page">
              <div class="bar">
                <h2>{{ onlyFavorites ? '我的收藏' : '常用应用' }}</h2>
                <button class="end blue" @click="onlyFavorites = !onlyFavorites">
                  {{ onlyFavorites ? '常用应用' : '我的收藏' }}
                </button>
                <button @click="customize('apps')">管理收藏</button>
              </div>
              <div class="apps">
                <a v-for="item in onlyFavorites ? favorites : apps.slice(0, 8)" :key="item.id" :href="item.url"
                  ><svg class="line" viewBox="0 0 24 24"><path :d="paths[item.icon]" /></svg>{{ item.name }}</a
                >
              </div>
              <p v-if="onlyFavorites && !favorites.length">通过管理收藏添加应用。</p>
            </article>
            <article v-if="manage">
              <div class="bar">
                <h2>站点管理</h2>
                <button class="edit-tools end" title="定制站长专栏" aria-label="定制站长专栏" @click="customize('tools')">
                  <svg class="line" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path :d="paths[6]" /></svg>
                </button>
              </div>
              <div class="apps">
                <a
                  v-for="item in tools"
                  :key="item.id"
                  :href="item.url"
                  :target="item.id === 'mail' ? '_blank' : undefined"
                  rel="noopener noreferrer"
                  ><svg class="line" viewBox="0 0 24 24"><path :d="paths[item.icon]" /></svg>{{ item.name
                  }}{{ item.id === 'mail' ? ' ↗' : '' }}</a
                >
              </div>
            </article>
            <article class="files" v-else>
              <div class="bar">
                <h2>我的文件</h2>
                <div class="end filters">
                  <button :class="{ active: !starred }" @click="starred = false">最近</button
                  ><button :class="{ active: starred }" @click="starred = true">星标</button>
                </div>
                <select v-model="kind" aria-label="文件类型">
                  <option value="">全部类型</option>
                  <option v-for="(label, id) in types" :key="id" :value="id">{{ label }}</option>
                </select>
                <button v-if="canCreate || office" class="primary" @click="newDialog?.showModal()">＋ 新建</button>
              </div>
              <p v-if="starError" role="alert">{{ starError }}</p>
              <div class="file head">
                <div>名称</div>
                <span>所在位置</span><button @click="asc = !asc">更新时间 {{ asc ? '↑' : '↓' }}</button>
              </div>
              <div class="file" v-for="f in page || kind || starred ? files : files.slice(0, 8)" :key="f.id">
                <a :href="f.url" :title="f.name"
                  ><FileIcon :kind="f.kind" /><b>{{ f.name }}</b></a
                ><span>{{ f.location }}</span
                ><span>{{ f.at ? timeAgo(f.at) : '—' }}</span>
                <button
                  class="star"
                  :disabled="saving"
                  :aria-label="'星标 ' + f.name"
                  :aria-pressed="stars.includes(f.id)"
                  @click="star(f.id)"
                >
                  <svg class="line" viewBox="0 0 24 24"><path :d="paths[13]" /></svg>
                </button>
              </div>
              <p v-if="!files.length" class="empty">
                {{ loading ? '正在读取…' : starred ? '暂无匹配的星标文件' : '暂无匹配的文件' }}
              </p>
              <div v-if="features.drive || (!page && files.length > 8)" class="rule flex muted">
                <a v-if="features.drive" :href="cloud"
                  >{{ features.terms ? '浏览云盘全部目录' : '前往云盘开通存储' }} ↗</a
                >
                <a v-if="!page && files.length > 8" href="/dashboard?view=files" class="end blue">更多文件 →</a>
              </div>
            </article>
          </div>
          <aside>
            <article class="profile">
              <div class="flex">
                <span class="avatar"
                  ><img v-if="user.avatar" :src="user.avatar" alt="" /><template v-else>{{
                    user.name.slice(0, 1)
                  }}</template></span
                >
                <div>
                  <strong>{{ user.name }}</strong><em>{{ features.admin ? '站长' : '个人账号' }}</em>
                </div>
                <a class="end blue" href="/account?tab=settings">账户设置</a>
              </div>
              <template v-if="storage"
                ><div class="rule flex">
                  <b>云盘用量</b
                  ><span class="end muted"
                    >{{ formatSize(storage.used) }} / {{ storage.quota ? formatSize(storage.quota) : '不限' }}</span
                  >
                </div>
                <div class="meter" v-if="storage.quota">
                  <div :style="{ width: Math.min(100, (100 * storage.used) / storage.quota) + '%' }"></div></div
              ></template>
            </article>
            <article class="admin" v-if="features.admin && !manage">
              <div class="bar">
                <h2>站点管理</h2>
                <button class="edit-tools end" title="定制站长专栏" aria-label="定制站长专栏" @click="customize('tools')">
                  <svg class="line" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path :d="paths[6]" /></svg>
                </button>
              </div>
              <div class="tools">
                <a
                  v-for="item in pinned"
                  :key="item.id"
                  :href="item.url"
                  :target="item.id === 'mail' ? '_blank' : undefined"
                  rel="noopener noreferrer"
                  ><svg class="line" viewBox="0 0 24 24"><path :d="paths[item.icon]" /></svg>{{ item.name }}</a
                >
              </div>
              <div class="rule flex muted">受信任的设备<a class="end blue" href="/account?tab=settings">管理</a></div>
            </article>
            <article class="messages">
              <div class="bar">
                <h2>消息中心</h2>
                <a href="/messages" class="end blue">全部消息</a>
              </div>
              <a v-if="unread.requests" href="/messages" class="row">{{ unread.requests }} 个待处理的好友申请</a>
              <a
                class="row"
                v-for="c in chats"
                :key="c.user.id"
                :href="'/messages?with=' + encodeURIComponent(c.user.id)"
              >
                <span
                  >{{ c.user.name }}<em>{{ c.unread ? c.unread + ' 条未读消息' : '最近会话' }}</em></span
                ><span class="end">{{ timeAgo(c.at) }}</span>
              </a>
              <p v-if="!chats.length && !unread.requests">{{ loading ? '正在读取…' : '暂无会话' }}</p>
            </article>
          </aside>
        </div>
      </template>
    </main>
    <dialog ref="layout">
      <div class="bar">
        <h2>{{ mode === 'apps' ? '管理收藏' : '定制站长专栏' }}</h2>
        <button class="end" aria-label="关闭" @click="layout?.close()">✕</button>
      </div>
      <div
        v-for="item in [...ordered(choices, selected, 0), ...choices.filter((x) => !selected.includes(x.id))]"
        :key="item.id"
        class="flex option"
      >
        <label><input type="checkbox" v-model="selected" :value="item.id" />{{ item.name }}</label>
        <button
          v-if="selected.indexOf(item.id) > 0"
          class="end"
          :aria-label="'上移' + item.name"
          @click="moveUp(item.id)"
        >
          ↑ 上移
        </button>
      </div>
      <p v-if="saveError" role="alert">{{ saveError }}</p>
      <button class="primary end" :disabled="saving" @click="save">保存</button>
    </dialog>
    <dialog ref="newDialog">
      <div class="bar">
        <h2>新建</h2>
        <button class="end" aria-label="关闭" @click="newDialog?.close()">✕</button>
      </div>
      <button class="row" v-if="canCreate" @click="createDoc">协作文档</button>
      <template v-if="office">
        <label class="rule"
          >团队草稿<select v-model="teamId">
            <option v-for="team in teams" :key="team.id" :value="team.id">{{ team.name }}</option>
          </select></label
        >
        <button
          v-for="[ext, label] in [
            ['docx', 'Word 文档'],
            ['xlsx', 'Excel 表格'],
            ['pptx', 'PowerPoint 演示'],
          ]"
          :key="ext"
          class="row"
          :disabled="creating"
          @click="createDraft(ext)"
        >
          <FileIcon :kind="kindOf('a.' + ext)" />{{ label }}
        </button></template
      >
    </dialog>
  </div>
</template>
<style scoped>
.workspace {
  --card: var(--surface);
  --sub: var(--muted);
  --blue: var(--accent);
  --tint: var(--accent-soft);
  --hover: color-mix(in srgb, var(--surface) 42%, var(--bg-tint));
  --canvas: color-mix(in srgb, var(--bg-tint) 52%, var(--bg));
  background: var(--canvas);
  font-size: 14px;
  line-height: 1.55;
  min-height: 100vh;
}
.line {
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linejoin: round;
  stroke-linecap: round;
  fill: none;
}
.brand {
  padding-left: 0;
  font-weight: 700;
  letter-spacing: -0.5px;
  font-size: 20px;
  color: var(--text);
}
.avatar {
  padding: 0;
  overflow: hidden;
}
.avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.child {
  padding: 24px 0;
  --header-h: 108px;
}
.file > a svg,
.row svg {
  width: 25px;
  height: 25px;
}
.option {
  min-height: 40px;
}
.error {
  padding: 10px;
}
.profile strong,
.row span,
#results a {
  overflow-wrap: anywhere;
}
@media (max-width: 780px) {
  .brand {
    font-size: 16px;
  }
  .child {
    --header-h: 140px;
  }
  .workspace header {
    position: relative;
  }
}
nav,
main,
.tabs {
  width: min(1440px, 95%);
  margin: auto;
}
header {
  background: var(--canvas);
  border-bottom: 1px solid var(--line);
  color: var(--text-2);
  position: sticky;
  top: 0;
  z-index: 12;
}
nav,
.tabs,
.flex,
button,
a,
label,
.search,
.file,
.bar {
  display: flex;
  align-items: center;
  gap: 10px;
}
nav {
  height: 58px;
}
.brand > svg {
  width: 29px;
}
strong {
  font-size: 20px;
  letter-spacing: -0.6px;
}
.sep {
  height: 18px;
  border-left: 1px solid var(--line);
  margin: 0 4px;
}
button,
input,
select,
a {
  font: inherit;
  color: inherit;
  border: 0;
  background: transparent;
}
button,
a,
select {
  cursor: pointer;
  border-radius: 5px;
  padding: 7px 9px;
  transition:
    background 0.16s,
    color 0.16s;
  text-decoration: none;
}
button:hover,
a:hover,
select:hover {
  background: var(--hover);
  color: var(--blue);
}
button:active,
a:active {
  background: var(--tint);
}
:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 1px;
}
.end {
  margin-left: auto;
}
.blue,
.active {
  color: var(--blue);
}
.avatar {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: #2156ca;
  color: white;
  font: 600 15px 'Segoe UI';
  flex: none;
}
.profile .avatar {
  width: 44px;
  height: 44px;
  font-size: 21px;
}
.profile {
  background: linear-gradient(160deg, var(--tint), var(--card) 68%);
}
.profile strong {
  font-size: 17px;
  letter-spacing: 0;
}
.search {
  margin-left: 4%;
  width: min(42vw, 570px);
  position: relative;
  border: 1px solid var(--line);
  background: var(--hover);
  border-radius: 6px;
  padding: 0 11px;
  color: var(--sub);
}
.search:focus-within {
  border-color: var(--blue);
  box-shadow: 0 0 0 3px var(--tint);
}
input[type='search'] {
  outline: none;
  padding: 8px 0;
  width: 100%;
  color: var(--text);
  min-width: 0;
}
kbd {
  font: 12px 'Segoe UI';
  white-space: nowrap;
  border: 1px solid var(--line);
  background: var(--card);
  padding: 1px 5px;
  border-radius: 4px;
}
#results {
  position: absolute;
  top: 110%;
  left: 0;
  right: 0;
  background: var(--card);
  z-index: 4;
  box-shadow: 0 8px 30px #0a215322;
  border-radius: 8px;
  max-height: 55vh;
  overflow: auto;
  color: var(--text);
}
#results:not(:empty) {
  padding: 10px;
  border: 1px solid var(--line);
}
#results > * {
  width: 100%;
}
.tabs {
  gap: 32px;
  height: 47px;
}
.tabs a {
  position: relative;
  padding: 0 2px;
  height: 100%;
  border-radius: 0;
  background: none;
}
.tabs a:after {
  content: '';
  position: absolute;
  inset: auto 0 0;
  height: 3px;
  background: var(--blue);
  transform: scaleX(0);
  transition: transform 0.23s var(--ease);
}
.tabs .active:after {
  transform: scaleX(1);
}
.active {
  font-weight: 600;
}
svg {
  width: 18px;
  height: auto;
  flex: none;
}
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(320px, 28%);
  gap: 18px;
  margin-top: 20px;
}
.grid > * {
  min-width: 0;
}
article,
dialog,
section {
  background: var(--card);
  border-radius: 10px;
  border: 1px solid color-mix(in srgb, var(--line) 80%, transparent);
  padding: 18px 22px;
  margin: 0 0 16px;
  box-shadow: 0 2px 6px #16367103;
}
article:first-child {
  background: linear-gradient(145deg, color-mix(in srgb, var(--card) 78%, transparent), var(--card));
}
h2,
p,
h1 {
  margin: 0;
}
h2 {
  font-size: 17px;
  font-weight: 600;
  letter-spacing: 0.1px;
}
p,
em,
.muted,
.bar button,
small {
  font-size: 13px;
  color: var(--sub);
  font-style: normal;
}
em {
  display: block;
}
b {
  font-weight: 500;
}
.bar {
  margin-bottom: 12px;
  min-height: 32px;
}
.bar button {
  padding: 5px 7px;
}
.bar .edit-tools {
  color: var(--sub);
  padding: 7px;
}
.bar .edit-tools:hover {
  background: var(--tint);
}
.bar button:hover,
.bar .blue {
  color: var(--blue);
}
.primary,
.bar .primary {
  color: white;
  background: #2561e9;
  padding: 6px 14px;
}
.primary:hover {
  background: #164cca;
  color: white;
}
.apps,
.tools {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px 12px;
}
.apps a,
.tools > * {
  padding: 10px 5px;
  gap: 11px;
  text-align: left;
}
.apps svg {
  color: var(--blue);
  width: 20px;
}
.tools {
  grid-template-columns: 1fr 1fr;
  gap: 3px 12px;
}
.tools svg {
  color: var(--sub);
  width: 17px;
}
.tools a[target]:after {
  content: '↗';
  font-size: 12px;
  color: var(--sub);
  margin-left: -6px;
}
.tools :is(a, button):hover svg {
  color: var(--blue);
}
.rule {
  border-top: 1px solid var(--line);
  margin-top: 14px;
  padding-top: 14px;
}
.meter {
  height: 6px;
  border-radius: 4px;
  background: var(--line);
  margin: 11px 0 4px;
}
.meter div {
  width: 32%;
  height: 100%;
  border-radius: inherit;
  background: #3b78f6;
  animation: grow 0.55s var(--ease);
  transform-origin: left;
}
@keyframes grow {
  from {
    transform: scaleX(0);
  }
}
.file {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 22% 16% 32px;
  gap: 8px;
  border-bottom: 1px solid var(--line);
  min-height: 54px;
  padding: 0 8px;
  transition: background 0.18s;
}
.file:last-child {
  border: none;
}
.file:hover,
.head {
  background: var(--hover);
}
.file > a:first-child {
  min-width: 0;
  text-align: left;
  padding: 10px 0;
  gap: 12px;
}
.file b,
.file span {
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
.file span,
.head {
  color: var(--sub);
  font-size: 13px;
}
.head {
  min-height: 36px;
  border: 0;
}
.head button {
  padding: 0;
}
.star {
  padding: 6px;
  color: #9ca9bd;
}
.star[aria-pressed='true'] {
  color: #df9716;
}
.star[aria-pressed='true'] svg {
  fill: currentColor;
}
.star:hover svg {
  transform: scale(1.12);
}
.star svg {
  transition: transform 0.2s;
}

.row {
  width: 100%;
  text-align: left;
  padding: 10px 4px;
}
.row .end {
  font-size: 12px;
  white-space: nowrap;
  color: var(--sub);
}
.messages .row:before {
  content: '';
  width: 6px;
  height: 6px;
  flex: none;
  background: var(--blue);
  border-radius: 100%;
}
.messages .row {
  align-items: baseline;
}
.messages .row b {
  font-size: 14px;
}
.messages em {
  margin-top: 5px;
  font-size: 12px;
}
select {
  background: var(--card);
  border: 1px solid var(--line);
  padding: 5px 7px;
  font-size: 13px;
}
.count {
  color: var(--blue);
  font-size: 14px;
}
.filters {
  display: flex;
  gap: 4px;
  background: var(--hover);
  padding: 3px;
  border-radius: 6px;
}
.filters button {
  padding: 4px 10px;
}
.filters .active {
  background: var(--card);
  box-shadow: 0 1px 4px #10325d1c;
  color: var(--blue);
}
.empty {
  padding: 38px 0;
  text-align: center;
}
dialog {
  margin: auto;
  color: inherit;
  width: min(430px, 94%);
  max-height: 86dvh;
}
dialog[open],
.appear {
  animation: enter 0.22s var(--ease);
}
@keyframes enter {
  from {
    opacity: 0;
    transform: translateY(4px);
  }
}
dialog::backdrop {
  background: #0b17384d;
}
dialog p {
  margin: 14px 0;
}
input[type='checkbox'] {
  width: 16px;
  height: 16px;
  accent-color: var(--blue);
}
section {
  margin-top: 24px;
}
@media (max-width: 1000px) {
  .apps {
    grid-template-columns: repeat(3, 1fr);
  }
  .grid {
    gap: 12px;
  }
  .wide {
    display: none;
  }
  .search {
    margin-left: 1%;
  }
  article {
    padding: 14px;
  }
  .file {
    grid-template-columns: minmax(0, 1fr) 20% 30px;
  }
  .file > *:nth-child(2) {
    display: none;
  }
}
@media (max-width: 780px) {
  .grid {
    margin-top: 12px;
  }
  .apps {
    grid-template-columns: repeat(2, 1fr);
  }
  .tabs {
    gap: 22px;
    height: 43px;
    overflow-x: auto;
    white-space: nowrap;
    scrollbar-width: none;
  }
  nav {
    flex-wrap: wrap;
    gap: 6px;
    height: auto;
    padding: 9px 0;
  }
  nav > strong {
    font-size: 17px;
  }
  .search {
    width: 100%;
    order: 5;
    margin: 2px 0 0;
  }
  .bar {
    flex-wrap: wrap;
    gap: 6px;
  }
  .bar h2 {
    font-size: 16px;
  }
  .filters button {
    padding: 4px 7px;
  }
  .file {
    grid-template-columns: minmax(0, 1fr) 68px 28px;
    gap: 3px;
    padding: 0 3px;
  }
  .file span,
  .head {
    font-size: 12px;
  }
  .file > a:first-child {
    gap: 8px;
    font-size: 13px;
  }
  .file .star {
    padding: 4px;
  }
  article {
    margin-bottom: 12px;
    padding: 12px;
  }
  .grid > div {
    display: contents;
  }
  .grid {
    display: flex;
    flex-direction: column;
    gap: 0;
  }
  .overview .files {
    order: 2;
  }
  .tools {
    grid-template-columns: repeat(3, 1fr);
    gap: 4px;
  }
  .tools > * {
    gap: 5px;
    font-size: 13px;
    padding: 10px 0;
  }
  .tools a:after {
    display: none;
  }
  .profile {
    order: 4;
  }
  .apps a {
    padding: 8px 4px;
  }
  .messages {
    order: 3;
  }
  aside {
    display: contents;
  }
  .file .muted {
    font-size: 12px;
  }
  nav button,
  nav a {
    padding: 4px;
  }
  .bar select {
    max-width: 90px;
  }
  .bar .primary {
    padding: 6px 9px;
  }
  kbd {
    display: none;
  }
}
@media (max-width: 410px) {
  .tools {
    grid-template-columns: 1fr 1fr;
  }
  .files .bar h2 {
    width: 100%;
  }
  .filters.end {
    margin-left: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  *,
  *:before,
  *:after {
    transition: none !important;
    animation: none !important;
  }
}

.short { display:none; }
@media (max-width:680px) {
  .tabs { gap:0; justify-content:space-between; }
  .tabs a { gap:2px; font-size:13px; }
  .tabs .line,.long { display:none; }
  .short { display:inline; }
  .count { font-size:11px; }
  .search { margin-left:0; }
  nav { justify-content:space-between; }
}
@media (max-width:365px) {
  nav > b,.sep { display:none; }
}
</style>
