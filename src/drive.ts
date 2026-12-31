import { ref } from 'vue'
import { account, csrfToken, loadAccount } from './account'
import { fetchJson } from './content'

/** doc：团队文档的只读 Markdown 快照，值为文档 id。 */
export interface DriveEntry { name: string; path: string; dir: boolean; size: number; mtime: number; doc?: string }
export interface DriveListing { core_office?: boolean; path: string; read_only: boolean; items: DriveEntry[] }
export interface DriveMount { id: string; path: string; kind: 'local' | 'oss'; location: string; quota: number; read_only: boolean; used: number; files: number }
export interface StorageSummary { drive_enabled: boolean; images_enabled: boolean; agreed: boolean; terms_accepted_at: string | null; quota: number | null; max_image: number; used: number; images_used: number; drive_used: number }
export interface DriveCredential { id: string; kind: 'ssh_key' | 'app_password'; name: string; fingerprint: string; created_at: number; last_used: number | null }
export interface DriveAccount { login: string; email: string; legacy_password: boolean; credentials: DriveCredential[]; sftp_host: string; sftp_port: number; dav_url: string }
export interface DriveOverview { enabled: boolean; storage: StorageSummary; mounts?: DriveMount[]; account?: DriveAccount }
export interface DriveShare { id: string; name: string; paths: string[]; mode: 'read' | 'upload'; has_password: boolean; expires_at: number; max_uses: number; used: number; created_at: number; last_used: number | null; url: string }

/** 当前操作的团队空间（团队代号）；为空时是自己的云盘。文件接口都带上它。 */
export const driveTeam = ref('')
const scoped = (url: string) => driveTeam.value ? `${url}${url.includes('?') ? '&' : '?'}team=${driveTeam.value}` : url

/** 云盘接口与账户共用登录会话；写操作附带同一个 CSRF 令牌。 */
export async function driveApi<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  try {
    return await fetchJson<T>(scoped(`/api/drive${path}`), {
      method, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken() },
      ...(data === undefined ? {} : { body: JSON.stringify(data) }),
    })
  } catch (err) {
    if ((err as { status?: number }).status === 401) account.value = null
    throw err
  }
}

export const query = (params: Record<string, string | string[]>) => {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) for (const item of [value].flat()) search.append(key, item)
  return search.toString()
}

export const downloadUrl = (path: string, inline = false) => scoped(`/api/drive/download?${query({ path, ...(inline ? { inline: '1' } : {}) })}`)
export const zipUrl = (paths: string[]) => scoped(`/api/drive/zip?${query({ path: paths })}`)

export function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KiB', 'MiB', 'GiB', 'TiB']
  let value = bytes / 1024, unit = 0
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit++ }
  return `${value >= 100 ? value.toFixed(0) : value.toFixed(1)} ${units[unit]}`
}

export const joinPath = (base: string, name: string) => (base === '/' ? '' : base) + '/' + name
export const parentPath = (path: string) => path.split('/').slice(0, -1).join('/') || '/'
export const baseName = (path: string) => path.split('/').filter(Boolean).pop() ?? ''

export interface UploadTask {
  id: string; name: string; target: string; size: number; sent: number
  state: 'waiting' | 'uploading' | 'done' | 'error' | 'cancelled'; error?: string
  file: File; session?: string; abort?: () => void
}

const RESUME_KEY = 'copylee-drive-uploads'

/** 记住未完成的上传会话：刷新页面后重新选择同一文件即可从断点继续。 */
function remember(task: UploadTask) {
  try {
    const saved = JSON.parse(localStorage.getItem(RESUME_KEY) || '{}')
    const key = `${driveTeam.value}${task.target}|${task.size}|${task.file.lastModified}`
    if (task.session && task.state !== 'done') saved[key] = task.session
    else delete saved[key]
    localStorage.setItem(RESUME_KEY, JSON.stringify(saved))
  } catch { /* 隐私模式等情况下不支持续传记录 */ }
}

function recall(task: UploadTask): string | undefined {
  try { return JSON.parse(localStorage.getItem(RESUME_KEY) || '{}')[`${driveTeam.value}${task.target}|${task.size}|${task.file.lastModified}`] }
  catch { return undefined }
}

function sendChunk(url: string, chunk: Blob, onProgress: (loaded: number) => void, task: UploadTask) {
  return new Promise<number>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', url)
    xhr.setRequestHeader('Content-Type', 'application/octet-stream')
    xhr.setRequestHeader('X-CSRF-Token', csrfToken())
    xhr.upload.onprogress = event => onProgress(event.loaded)
    xhr.onload = () => {
      const data = (() => { try { return JSON.parse(xhr.responseText) } catch { return {} } })()
      if (xhr.status >= 200 && xhr.status < 300) resolve(data.received)
      else reject(Object.assign(new Error(typeof data.detail === 'string' ? data.detail : `上传失败 (${xhr.status})`), { status: xhr.status }))
    }
    xhr.onerror = () => reject(new Error('网络中断'))
    xhr.onabort = () => reject(Object.assign(new Error('已取消'), { cancelled: true }))
    task.abort = () => xhr.abort()
    xhr.send(chunk)
  })
}

/** 分块上传一个文件；网络中断时自动重试，从服务器记录的偏移继续。 */
export async function upload(task: UploadTask, onChange: () => void) {
  task.state = 'uploading'; task.error = undefined; onChange()
  try {
    let session = task.session ?? recall(task)
    let received = 0, chunk = 8 * 1024 * 1024
    if (session) {
      const state = await driveApi<{ received: number; size: number; path: string }>(`/uploads/${session}`).catch(() => undefined)
      if (state && state.size === task.size && state.path === task.target) received = state.received
      else session = undefined
    }
    if (!session) {
      const created = await driveApi<{ id: string; received: number; chunk: number }>('/uploads', 'POST', { path: task.target, size: task.size })
      session = created.id; chunk = created.chunk || chunk
    }
    task.session = session; task.sent = received; remember(task); onChange()
    let failures = 0
    while (received < task.size) {
      const part = task.file.slice(received, Math.min(received + chunk, task.size))
      try {
        received = await sendChunk(`/api/drive/uploads/${session}?offset=${received}`, part, loaded => { task.sent = received + loaded; onChange() }, task)
        failures = 0
      } catch (err) {
        const status = (err as { status?: number }).status
        if ((err as { cancelled?: boolean }).cancelled || (status && status < 500 && status !== 409) || ++failures > 5) throw err
        // 网络错误或偏移不一致：等一会儿再按服务器记录的进度继续。
        await new Promise(resolve => setTimeout(resolve, 1000 * failures))
        received = (await driveApi<{ received: number }>(`/uploads/${session}`)).received
      }
      task.sent = received; onChange()
    }
    await driveApi(`/uploads/${session}/finish`, 'POST')
    task.state = 'done'; task.sent = task.size; remember(task)
  } catch (err) {
    if ((err as { cancelled?: boolean }).cancelled) {
      task.state = 'cancelled'
      if (task.session) await driveApi(`/uploads/${task.session}/cancel`, 'POST').catch(() => {})
      task.session = undefined; remember(task)
    } else {
      task.state = 'error'; task.error = err instanceof Error ? err.message : '上传失败'
    }
  } finally {
    task.abort = undefined; onChange()
  }
}

export async function ensureSignedIn() {
  await loadAccount()
  return account.value
}

/** 秒级时间戳 → 2026/10/25 08:30（月、日补零，长度固定）。 */
export function formatTime(seconds: number | null | undefined) {
  if (!seconds) return ''
  return new Date(seconds * 1000).toLocaleString('zh-CN', { hour12: false, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

/** 云盘子域名（cloud.）对应的主站地址；在主站本身时为空串，链接保持相对路径。 */
export const mainSite = location.hostname.startsWith('cloud.') ? location.origin.replace('//cloud.', '//') : ''

/** 登录、注册与反馈都在主站完成（Passkey 与 ESA 验证码只对主站有效），完成后回到当前页面。 */
export const accountUrl = (query = '') => mainSite
  ? `${mainSite}/account?${query ? `${query}&` : ''}next=${encodeURIComponent(location.href)}`
  : `/account?${query ? `${query}&` : ''}next=${encodeURIComponent(location.pathname + location.search)}`

export interface StorageTermsDocument { version: string; title: string; sections: { heading: string; paragraphs: string[] }[]; agreed: boolean; accepted_at: string | null }

/** 云盘与图床使用协议只向已开通的用户提供，同意后才能使用这两项功能。 */
export const termsApi = {
  get: () => fetchJson<StorageTermsDocument>('/api/storage/terms', { credentials: 'same-origin' }),
  accept: (version: string) => fetchJson<{ agreed: true; accepted_at: string }>('/api/storage/terms', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken() },
    body: JSON.stringify({ version }),
  }),
}

/** 手机宽度（与样式里的 760px 断点一致）：文件管理切换为移动端布局。 */
const narrow = matchMedia('(max-width: 760px)')
export const isMobile = ref(narrow.matches)
narrow.addEventListener('change', event => { isMobile.value = event.matches })

/** 视口宽度：移动端文件名按可用宽度从中间省略。 */
export const viewportWidth = ref(innerWidth)
addEventListener('resize', () => { viewportWidth.value = innerWidth }, { passive: true })
