import { nextTick, ref, shallowRef, type Component } from 'vue'
import { prepareContent, site } from './content'

// 只接管使用同一导航栏的主站页面。登录回调、管理控制台、全屏游戏等仍走浏览器导航。
export const views = {
  account: () => import('./components/AccountPage.vue'),
  games: () => import('./games/GamesPage.vue'),
  docs: () => import('./components/docs/DocsList.vue'),
  teams: () => import('./components/teams/TeamsList.vue'),
  messages: () => import('./components/messages/MessagesPage.vue'),
}
const readingPath = /^\/(?:(?:posts|notes)(?:\/[^/]+)?|privacy)\/?$/
function supported(url: URL) {
  return url.origin === location.origin && !location.hostname.startsWith('cloud.') &&
    (readingPath.test(url.pathname) || /^\/(?:dashboard|scut|account|docs|teams|messages|games(?:\/(?:sheep|watermelon|dungeon))?)?\/?$/.test(url.pathname))
}

const metadata = 'meta[name="description"],meta[property^="og:"],link[rel="canonical"],script[type="application/ld+json"]'
function readingPage(doc: Document) {
  const header = doc.getElementById('reading-header')
  if (!header || !doc.querySelector('main.reading-main') || !doc.getElementById('content-versions')) return
  return {
    name: header.dataset.name ?? '',
    cloud: header.dataset.siteCloud ?? '',
    title: doc.title,
    head: [...doc.head.querySelectorAll(metadata)],
    slug: doc.body.dataset.slug ?? '',
    revision: doc.body.dataset.postRevision ?? '',
    nodes: [...doc.body.querySelectorAll(':scope > .reading-progress, :scope > main.reading-main, :scope > .reading-footer, :scope > .float-top, :scope > #content-versions')],
  }
}
export type ReadingPage = NonNullable<ReturnType<typeof readingPage>>
interface Route { url: URL; reading?: ReadingPage; view?: Component }
export const route = shallowRef<Route>({ url: new URL(location.href), reading: readingPage(document) })
export const navigating = ref(false)

async function prepare(url: URL, signal: AbortSignal): Promise<Route> {
  if (readingPath.test(url.pathname)) {
    const response = await fetch(url, {
      signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
      mode: 'same-origin', redirect: 'error',
    })
    if (!response.ok || !response.headers.get('content-type')?.includes('text/html')) throw Error('无法读取页面')
    const doc = new DOMParser().parseFromString(await response.text(), 'text/html')
    const reading = readingPage(doc)
    if (!reading) throw Error('阅读页面结构不匹配')
    return { url, reading }
  }
  const name = url.pathname.split('/')[1] as keyof typeof views
  const [page] = await Promise.all([views[name]?.(), prepareContent(url.pathname === '/')])
  return { url, view: page?.default }
}

function updateHead({ url, reading }: Route) {
  document.head.querySelectorAll(metadata).forEach(node => node.remove())
  if (reading) {
    document.head.append(...reading.head)
    document.title = reading.title
  } else {
    const labels: Record<string, string> = { dashboard: '工作台', account: 'Account', scut: 'SCUT', games: 'Games', teams: '团队', docs: '文档', messages: '私信' }
    const label = labels[url.pathname.split('/')[1]]
    document.title = (label ? label + ' · ' : '') + (site.value?.name ?? 'Copy Lee')
    const meta = document.createElement('meta')
    meta.name = 'description'
    meta.content = 'copylee 的个人主页：笔记、开源项目与个人服务入口。'
    document.head.append(meta)
  }
}

// 等待异步内容撑开页面，用户开始交互后立即停止校正。
let releaseScroll: (() => void) | undefined
function anchorId(hash: string) {
  let id = hash.slice(1)
  try { id = decodeURIComponent(id) } catch {}
  return id
}

export function restoreScroll(hash: string, position?: number) {
  releaseScroll?.()
  const id = anchorId(hash)
  const align = () => {
    const target = position == null && id ? document.getElementById(id) : null
    if (target) target.scrollIntoView({ behavior: 'instant', block: 'start' })
    else window.scrollTo({ top: position ?? 0, behavior: 'instant' })
  }
  align()
  if (!id && !position) return
  const observer = new ResizeObserver(align)
  observer.observe(document.body)
  const events = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const
  const release = () => {
    observer.disconnect()
    clearTimeout(timer)
    for (const event of events) removeEventListener(event, release)
  }
  const timer = setTimeout(release, 1500)
  for (const event of events) addEventListener(event, release, { passive: true })
  releaseScroll = release
}

export function startNavigation() {
  if (!supported(route.value.url)) return
  const previous = history.scrollRestoration
  history.scrollRestoration = 'manual'
  let counter = Date.now()
  let current = counter
  const positions = new Map<number, number>()
  history.replaceState({ ...history.state, pageId: current }, '')
  let active: AbortController | undefined

  async function navigate(url: URL, pop: boolean) {
    active?.abort()
    active = new AbortController()
    const { signal } = active
    const old = route.value.url
    const same = old.pathname === url.pathname && old.search === url.search &&
      (url.pathname !== '/' || Boolean(old.hash) === Boolean(url.hash))
    navigating.value = !same
    try {
      const target = same ? undefined : await prepare(url, signal)
      if (signal.aborted) return
      releaseScroll?.()
      positions.set(current, scrollY)
      current = pop && history.state?.pageId != null ? history.state.pageId : ++counter
      if (!pop) history.pushState({ pageId: current }, '', url)
      else if (history.state?.pageId == null) history.replaceState({ ...history.state, pageId: current }, '')
      if (target) {
        route.value = target
        updateHead(target)
        await nextTick()
        if (signal.aborted) return
        const main = document.querySelector('main')
        if (main) {
          main.tabIndex = -1
          main.focus({ preventScroll: true })
          if (main.animate && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
            main.animate([{ opacity: .35, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }],
              { duration: 220, easing: 'cubic-bezier(.2,.8,.2,1)' })
          }
        }
      }
      if (same && !pop && url.hash) {
        document.getElementById(anchorId(url.hash))?.scrollIntoView()
      } else {
        restoreScroll(url.hash, pop ? positions.get(current) : undefined)
      }
    } catch {
      if (!signal.aborted) {
        if (pop || location.href === url.href) location.reload()
        else location.assign(url.href)
      }
    } finally {
      if (!signal.aborted) navigating.value = false
    }
  }
  function click(event: MouseEvent) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return
    const a = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null
    if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download') || a.isContentEditable || a.relList.contains('external')) return
    if (!(a instanceof HTMLAnchorElement)) return
    let url: URL
    try { url = new URL(a.href) } catch { return }
    if (!supported(url)) return
    event.preventDefault()
    if (url.href === location.href && url.pathname === route.value.url.pathname) {
      active?.abort()
      navigating.value = false
      releaseScroll?.()
      if (url.hash) document.getElementById(anchorId(url.hash))?.scrollIntoView()
      else window.scrollTo({ top: 0 })
      return
    }
    void navigate(url, false)
  }
  const back = () => {
    const url = new URL(location.href)
    if (supported(url)) void navigate(url, true)
    else location.reload()
  }
  document.addEventListener('click', click)
  window.addEventListener('popstate', back)
  return () => {
    active?.abort()
    releaseScroll?.()
    document.removeEventListener('click', click)
    window.removeEventListener('popstate', back)
    history.scrollRestoration = previous
  }
}
