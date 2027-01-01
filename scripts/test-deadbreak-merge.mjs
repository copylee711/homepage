import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mergeProgress } from '../src/games/deadbreakMerge.ts'

const pc = { v: 1, coins: 82, runs: 14, upgrades: { crew: 6, arms: 1 },
  guns: ['rifle', 'laser'], feats: ['a'], best: { score: 120, sector: 5 },
  daily: { day: 5, score: 999 }, defense: { wave: 8, score: 140, time: 70, kills: 12 } }
const mobile = { v: 1, coins: 37, runs: 16, upgrades: { crew: 1, arms: 4 },
  guns: ['rifle', 'bow'], feats: ['b'], best: { score: 170, sector: 3 },
  daily: { day: 6, score: 80 }, defense: { wave: 7, score: 155, time: 65, kills: 9 } }

test('merge independent progress without adding balances or duplicating unlocks', () => {
  for (const [a, b] of [[pc, mobile], [mobile, pc]]) {
    const result = mergeProgress(a, b)
    assert.equal(result.coins, 82)
    assert.equal(result.runs, 16)
    assert.deepEqual(result.upgrades, { crew: 6, arms: 4 })
    assert.deepEqual(result.best, { score: 170, sector: 5 })
    assert.deepEqual(result.guns.sort(), ['bow', 'laser', 'rifle'])
    assert.deepEqual(result.feats.sort(), ['a', 'b'])
    assert.deepEqual(result.daily, mobile.daily)
    assert.deepEqual(result.defense, mobile.defense)
    assert.deepEqual(mergeProgress(result, b), result)
  }
})
test('same-day best and defense tie break', () => {
  const result = mergeProgress(pc, { ...mobile, daily: { day: 5, score: 1 },
    defense: { ...mobile.defense, score: 140 } })
  assert.deepEqual(result.daily, pc.daily)
  assert.deepEqual(result.defense, pc.defense)
})
