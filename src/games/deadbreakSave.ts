import { ref } from 'vue'
import { account, accountApi } from '../account'

type Progress = { v: number; coins: number; runs: number; upgrades: Record<string, number>; best?: { score: number } }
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
function summary(p: Progress) {
  const levels = Object.values(p.upgrades).reduce((sum, n) => sum + Number(n), 0)
  return p.runs + ' 局 · 物资 ' + p.coins + ' · 强化 ' + levels + ' 级 · 最高 ' + (p.best?.score ?? 0)
}

export function useDeadbreakSave() {
  const choice = ref<{ local: string; cloud: string; select: (local: boolean) => void }>()
  const notice = ref('')
  let key = '', revision = 0, writing = false
  let current: Progress | null = null, pending: Progress | null = null
  function cache() {
    return store(key, { revision, progress: current, dirty: !!pending })
  }
  async function flush() {
    if (writing || !pending || !key) return
    writing = true
    try {
      while (pending) {
        const progress: Progress = pending
        const owner = key
        const result = await accountApi<{ revision: number }>(path, 'PUT', { revision, progress })
        if (key !== owner) continue
        revision = result.revision
        if (progress === pending) pending = null
        cache()
        notice.value = ''
      }
    } catch (error) {
      const conflict = (error as { status?: number }).status === 409
      notice.value = conflict ? '另一设备更新了进度，下次打开时选择存档' : '云存档未同步，请检查网络或重新登录'
      if (!cache()) notice.value = '存档失败，请勿关闭页面'
    } finally { writing = false }
  }
  function save(progress: Progress) {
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
    const candidate = cached?.dirty ? cached.progress : guestSave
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
    if (valid(candidate) && (cached?.dirty || hasGuest) && JSON.stringify(candidate) !== JSON.stringify(current)) {
      const useLocal = !current || (cached?.dirty && cached.revision === revision) ||
        await new Promise<boolean>(resolve => {
          choice.value = { local: summary(candidate), cloud: summary(current!), select(local) {
            choice.value = undefined
            resolve(local)
          } }
        })
      if (useLocal) pending = current = candidate
      else if (!store(key + ':backup', candidate)) return
    }
    if (cache() && !cached?.dirty && hasGuest && current) {
      try { localStorage.removeItem(guest) } catch { /* 保留旧档 */ }
    }
    await flush()
  }
  return { choice, notice, connect, save, flush, load: () => key ? current : read(guest) }
}
