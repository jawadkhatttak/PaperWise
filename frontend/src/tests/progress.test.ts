import { describe, expect, it } from 'vitest'
import { formatRemaining } from '../pages/MockExamPage'
import type { Attempt } from '../storage/db'
import { chapterStats, summary, toRevisit, weakChapters, weakTopics } from '../storage/progress'

let n = 0
const make = (chapter: number, awarded: number, max: number, over: Partial<Attempt> = {}): Attempt => {
  n += 1
  return {
    uid: `u${n}`, at: n, questionKey: `q${n}`, questionText: 'q', classLevel: 9, subject: 'chemistry', chapter,
    chapterTitle: `Chapter ${chapter}`, topic: null, type: 'short', mode: 'chapter', awarded, max, correct: null, method: 'rubric', ...over,
  }
}

describe('progress statistics', () => {
  it('calculates chapter accuracy from marks, not question counts', () => {
    expect(chapterStats([make(1, 1, 1), make(1, 0, 4)], 9, 'chemistry')[0].accuracy).toBeCloseTo(0.2)
  })

  it('needs enough attempts before calling a chapter weak', () => {
    const few = [make(2, 0, 1), make(2, 0, 1)]
    expect(weakChapters(few, 9, 'chemistry')).toEqual([])
    expect(weakChapters([...few, make(2, 0, 1)], 9, 'chemistry').map((s) => s.chapter)).toEqual([2])
  })

  it('keeps classes separate', () => {
    const attempts = [make(3, 0, 1), make(3, 0, 1), make(3, 0, 1, { classLevel: 10 })]
    expect(weakChapters(attempts, 9, 'chemistry')).toEqual([])
  })

  it('lets recent success clear a weak chapter', () => {
    const old = Array.from({ length: 10 }, () => make(4, 0, 1))
    const recent = Array.from({ length: 20 }, () => make(4, 1, 1))
    expect(weakChapters([...old, ...recent], 9, 'chemistry')).toEqual([])
  })

  it('counts only checkable answers as correct or incorrect', () => {
    const totals = summary([make(1, 1, 1, { correct: true }), make(1, 0, 1, { correct: false }), make(1, 2, 4)])
    expect(totals).toMatchObject({ attempts: 3, correct: 1, incorrect: 1 })
    expect(totals.accuracy).toBeCloseTo(0.5)
  })

  it('revisits only questions whose latest attempt was poor', () => {
    const attempts = [
      make(1, 0, 1, { questionKey: 'fixed', at: 1 }), make(1, 1, 1, { questionKey: 'fixed', at: 2 }),
      make(1, 0, 1, { questionKey: 'open', at: 3 }),
    ]
    expect(toRevisit(attempts, 9, 'chemistry').map((a) => a.questionKey)).toEqual(['open'])
  })

  it('finds weak topics', () => {
    const attempts = [make(6, 0, 4, { topic: 'Molarity' }), make(6, 1, 4, { topic: 'Molarity' })]
    expect(weakTopics(attempts, 9, 'chemistry')[0]).toMatchObject({ topic: 'Molarity', attempts: 2 })
  })

  it('formats the exam timer', () => {
    expect(formatRemaining(3 * 3600_000)).toBe('3:00:00')
    expect(formatRemaining(61_500)).toBe('0:01:02')
    expect(formatRemaining(-5)).toBe('0:00:00')
  })
})
