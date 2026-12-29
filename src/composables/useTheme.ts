import { ref } from 'vue'

export type Theme = 'light' | 'dark'

export type ThemeMode = Theme | 'system'

const STORAGE_KEY = 'theme'

// 初始值由 index.html 里的内联脚本在首屏绘制前写到 <html data-theme>
const theme = ref<Theme>(document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light')

function apply(next: Theme) {
  theme.value = next
  document.documentElement.dataset.theme = next
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', next === 'dark' ? '#0c0d10' : '#fcfcfd')
}

const system = window.matchMedia('(prefers-color-scheme: dark)')
const systemTheme = ref<Theme>(system.matches ? 'dark' : 'light')
const mode = ref<ThemeMode>('system')
let pending: Theme | undefined

function sharedPreference() {
  try {
    const value = document.cookie.match(/(?:^|;\s*)copylee_theme=(dark|light|system)(?:;|$)/)?.[1]
    if (value === 'light' || value === 'dark' || value === 'system') return value
  } catch {}
}

function localPreference() {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    if (value === 'light' || value === 'dark' || value === 'system') return value
  } catch {}
}

function share(next: ThemeMode) {
  if (!['copylee.cn', 'cloud.copylee.cn'].includes(location.hostname)) return
  try {
    document.cookie = 'copylee_theme=' + next + '; Domain=copylee.cn; Path=/; Max-Age=31536000; SameSite=Lax; Secure'
  } catch {}
}

function sync() {
  systemTheme.value = system.matches ? 'dark' : 'light'
  mode.value = sharedPreference() ?? localPreference() ?? 'system'
  const next = mode.value === 'system' ? systemTheme.value : mode.value
  // 本页写 Cookie 也会收到通知，保留正在进行的切换动画。
  if (next === pending) return
  pending = undefined
  if (next !== theme.value) apply(next)
}

// 仅迁移主站的手动选择，避免云盘旧偏好覆盖主站或锁定系统主题。
const previous = localPreference()
if (location.hostname === 'copylee.cn' && previous && !sharedPreference()) share(previous)
sync()
system.addEventListener('change', sync)
window.addEventListener('storage', event => {
  if (event.key === STORAGE_KEY || event.key === null) sync()
})
window.addEventListener('pageshow', sync)
window.addEventListener('focus', sync)
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) sync()
})
window.cookieStore?.addEventListener('change', event => {
  if ([...event.changed, ...event.deleted].some(cookie => cookie.name === 'copylee_theme')) sync()
})

type TransitionDocument = Document & {
  startViewTransition?: (update: () => void) => { ready: Promise<void>; finished: Promise<void> }
}

export function useTheme() {
  /** 切换主题；浏览器支持时，新主题从点击位置以圆形扩散开（样式见 base.css） */
  const select = (choice: ThemeMode, e: MouseEvent) => {
    mode.value = choice
    const next = choice === 'system' ? systemTheme.value : choice
    pending = next
    share(choice)
    try {
      localStorage.setItem(STORAGE_KEY, choice)
    } catch {
      // 隐私模式下存不了就只在本次会话生效
    }

    const doc = document as TransitionDocument
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (theme.value === next || !doc.startViewTransition || reduced) {
      pending = undefined
      apply(next)
      return
    }

    const root = document.documentElement
    root.style.setProperty('--vt-x', `${e.detail ? e.clientX : window.innerWidth}px`)
    root.style.setProperty('--vt-y', `${e.clientY}px`)
    // 过渡被跳过或中断时这两个 promise 会 reject，主题本身不受影响，忽略即可
    const update = () => {
      if (pending !== next) return
      pending = undefined
      apply(next)
    }
    const transition = doc.startViewTransition(update)
    transition.ready.catch(() => {})
    transition.finished.catch(() => {})
    // 过渡的回调要等下一帧；页面不在绘制（如窗口被遮挡）时兜底直接切换
    setTimeout(update, 400)
  }
  return { mode, systemTheme, select }
}
