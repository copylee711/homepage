import { ref } from 'vue'
import { account, accountApi } from '../account'

import { mergeProgress, type Progress } from './deadbreakMerge'
type Snapshot = { revision: number; progress: Progress | null; dirty?: boolean }
const path = '/deadbreak/save'
const guest = 'deadbreak_save'
function read(key: string) {
  try { return JSON.parse(localStorage.getItem(key) || 'null') } catch { return null }
}
function store(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); return true } catch { return false }
}
function valid(p: Progress | null): p is Progress {
  return !!p && p.v === 1 && Number.isSafeInteger(p.coins) && Number.isSafeInteger(p.runs) && !!p.upgrades
}
export function useDeadbreakSave() {
  const notice = ref('')
  let key = '', revision = 0, writing = false
  let current: Progress | null = null, pending: Progress | null = null
  function cache() {
    return store(key, { revision, progress: current, dirty: !!pending })
  }
  let onMerged: ((value: Progress) => void) | undefined
  async function flush() {
    if (writing || !pending || !key) return
    writing = true
    let retries = 0
    try {
      while (pending) {
        const progress: Progress = pending
        const owner = key
        let result: { revision: number }
        try {
          result = await accountApi(path, 'PUT', { revision, progress })
        } catch (error) {
          if ((error as { status?: number }).status !== 409 || ++retries > 3) throw error
          const latest = await accountApi<Snapshot>(path)
          if (owner !== key || !pending) continue
          revision = latest.revision
          if (valid(latest.progress)) {
            pending = current = mergeProgress(pending, latest.progress)
            cache()
            onMerged?.(current)
          }
          continue
        }
        if (key !== owner) continue
        revision = result.revision
        if (progress === pending) pending = null
        cache()
        notice.value = ''
      }
    } catch (error) {
      const conflict = (error as { status?: number }).status === 409
      notice.value = conflict ? '多台设备正在保存，点击重试合并' : '云存档未同步，请检查网络或重新登录'
      if (!cache()) notice.value = '存档失败，请勿关闭页面'
    } finally { writing = false }
  }
  function save(progress: Progress, apply?: (value: Progress) => void) {
    onMerged = apply
    if (!key) return store(guest, progress)
    pending = current = structuredClone(progress)
    const ok = cache()
    void flush()
    return ok
  }
  async function connect() {
    if (!account.value) return
    const next = guest + ':' + account.value.id
    if (key === next && !notice.value) return
    notice.value = ''
    pending = null
    key = next
    const cached: Snapshot | null = read(key)
    const guestSave = read(guest)

    let remote: Snapshot
    try { remote = await accountApi<Snapshot>(path) }
    catch {
      current = cached && valid(cached.progress) ? cached.progress : valid(guestSave) ? guestSave : null
      if (cached?.dirty) pending = current
      revision = cached?.revision ?? 0
      notice.value = '云存档暂不可用，正在使用本机账号进度'
      return
    }
    revision = remote.revision
    current = remote.progress
    const hasGuest = valid(guestSave) && (guestSave.runs || guestSave.coins || Object.values(guestSave.upgrades).some(Boolean))
    if (cached?.dirty && valid(cached.progress)) {
      current = current && cached.revision !== revision
        ? mergeProgress(cached.progress, current) : cached.progress
    }
    if (hasGuest) current = current ? mergeProgress(current, guestSave) : guestSave
    if (current && JSON.stringify(current) !== JSON.stringify(remote.progress)) pending = current
    if (cache() && hasGuest && current) {
      try { localStorage.removeItem(guest) } catch { /* 保留旧档 */ }
    }
    await flush()
  }
  return { notice, connect, save, flush, load: () => key ? current : read(guest) }
}
