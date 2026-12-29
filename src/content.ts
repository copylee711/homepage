import { computed, reactive, ref } from 'vue'
import type { NoteSummary, SiteContent, PostSummary, Repo } from './types'

export const site = ref<SiteContent>()
export const repos = ref<Repo[]>([])
export const posts = ref<PostSummary[]>([])
export const notes = ref<NoteSummary[]>([])
export const contentStatus = reactive({ loading: true, error: '', stale: false })
// 仅复用短期的公开站点配置，账户、权限和各页数据仍由各自接口获取。
const cacheKey = 'copylee.site.v1'
const onHome = () => location.pathname === '/' && !location.hostname.startsWith('cloud.')
let homeLoaded = false
let versions = { site: 0, repos: 0, posts: 0, notes: 0 }
let timer: ReturnType<typeof setTimeout> | undefined
let failures = 0
let active: Promise<void> | undefined

export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { cache: 'no-store', signal: AbortSignal.timeout(15000), ...init })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const detail = data.detail
    const description = Array.isArray(detail) ? detail.map((entry: {loc?: string[]; msg?: string}) => `${entry.loc?.slice(1).join('.') ?? ''}：${entry.msg ?? '内容无效'}`).join('；') : `请求失败 (${response.status})`
    const error = new Error(typeof detail === 'string' ? detail : description)
    Object.assign(error, { status: response.status })
    throw error
  }
  return response.json()
}

async function refresh(force = false, home = onHome()) {
  if (!force && document.getElementById('content-versions')) return // 阅读页由 mountLive 检查版本
  if (active) return active
  active = (async () => {
    try {
      // 首次加载和强制刷新本就要取最新内容，不必先等版本接口。
      const next = force ? { ...versions } : await fetchJson<typeof versions>('/api/version')
      const [siteData, repoData, postData, noteData] = await Promise.all([
        force || next.site !== versions.site ? fetchJson<{ site: SiteContent; revision: number }>('/api/site') : null,
        home && (force || next.repos !== versions.repos) ? fetchJson<{ items: Repo[]; revision: number }>('/api/repos') : null,
        home && (force || next.posts !== versions.posts) ? fetchJson<{ items: PostSummary[]; revision: number }>('/api/posts') : null,
        home && (force || next.notes !== versions.notes) ? fetchJson<{ items: NoteSummary[]; revision: number }>('/api/notes') : null,
      ])
      if (siteData) {
        site.value = siteData.site
        next.site = siteData.revision
        try {
          sessionStorage.setItem(cacheKey, JSON.stringify({ site: siteData.site, time: Date.now() }))
        } catch {}
      }
      if (repoData) { repos.value = repoData.items; next.repos = repoData.revision }
      if (postData) { posts.value = postData.items; next.posts = postData.revision }
      if (noteData) { notes.value = noteData.items; next.notes = noteData.revision }
      if (home) homeLoaded = true
      versions = home ? next : { ...versions, site: next.site }
      contentStatus.error = ''; contentStatus.stale = false; failures = 0
    } catch (error) {
      contentStatus.error = error instanceof Error ? error.message : '内容加载失败'
      contentStatus.stale = !!site.value
      failures = Math.min(failures + 1, 4)
    } finally {
      contentStatus.loading = false
      active = undefined
    }
  })()
  return active
}

// 从阅读页或子页面首次进入首页时，先取齐列表再交换正文。
export async function prepareContent(home: boolean) {
  if (active && (!site.value || (home && !homeLoaded))) await active
  if (!site.value || (home && !homeLoaded)) await refresh(true, home)
  if (!site.value || (home && !homeLoaded)) throw Error('内容暂时不可用')
}

export async function reloadContent() {
  await refresh(true)
  schedule()
}

function schedule() {
  clearTimeout(timer)
  if (!document.hidden) timer = setTimeout(async () => { await refresh(); schedule() }, 30000 * 2 ** failures)
}

export function startContent() {
  if (!onHome()) {
    try {
      const cached = JSON.parse(sessionStorage.getItem(cacheKey) ?? 'null')
      if (cached?.site?.name && Array.isArray(cached.site.socials) && Date.now() - cached.time < 300_000) {
        site.value = cached.site
      }
    } catch {}
  }
  reloadContent()
  const visible = async () => {
    clearTimeout(timer)
    if (!document.hidden) { await refresh(); schedule() }
  }
  document.addEventListener('visibilitychange', visible)
  return () => { clearTimeout(timer); document.removeEventListener('visibilitychange', visible) }
}

export const ready = computed(() => !!site.value)
