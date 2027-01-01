type Stats = Record<string, number>
export type Progress = {
  v: number
  coins: number
  runs: number
  upgrades: Stats
  best?: Stats
  totalKills?: number
  threatMax?: number
  guns?: string[]
  feats?: string[]
  runHints?: string[]
  daily?: { day: number; score: number }
  defense?: { score: number; wave: number; time: number; kills: number }
}

function maxima(a: Stats = {}, b: Stats = {}) {
  return Object.fromEntries(Object.keys({ ...a, ...b }).map(k => [k, Math.max(a[k] ?? 0, b[k] ?? 0)]))
}

// 仅合并独立进度或发生版本冲突的写入。正常消费、装备选择和一次性遗物沿用当前档。
export function mergeProgress(current: Progress, other: Progress): Progress {
  const merged = { ...current }
  merged.coins = Math.max(current.coins, other.coins)
  merged.runs = Math.max(current.runs, other.runs)
  merged.upgrades = maxima(current.upgrades, other.upgrades)
  merged.best = maxima(current.best, other.best)
  for (const k of ['totalKills', 'threatMax'] as const) {
    merged[k] = Math.max(current[k] ?? 0, other[k] ?? 0)
  }
  for (const k of ['guns', 'feats', 'runHints'] as const) {
    merged[k] = [...new Set([...(current[k] ?? []), ...(other[k] ?? [])])]
  }
  const d = other.daily, a = current.daily
  if (d && (!a || d.day > a.day || (d.day === a.day && d.score > a.score))) merged.daily = d
  const b = other.defense, c = current.defense
  if (b && (!c || b.score > c.score || (b.score === c.score && b.wave > c.wave))) merged.defense = b
  return merged
}
