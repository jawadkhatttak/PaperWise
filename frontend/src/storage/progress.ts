/** Accuracy and weak-topic calculations from stored attempts. */
import type { MockExam } from '../api/types'
import type { Attempt } from './db'

export const WEAK_THRESHOLD = 0.6
export const MIN_ATTEMPTS = 3
/** Only recent attempts count, so improvement shows up quickly. */
export const RECENT_WINDOW = 20

export interface ChapterStat {
  chapter: number
  title: string
  attempts: number
  awarded: number
  max: number
  /** Share of marks earned over the recent window, 0..1. */
  accuracy: number
  lastAt: number
}

export function chapterStats(attempts: Attempt[], classLevel: number, subject: string): ChapterStat[] {
  const groups = new Map<number, Attempt[]>()
  for (const attempt of attempts) {
    if (attempt.classLevel !== classLevel || attempt.subject !== subject || attempt.chapter === null || attempt.max <= 0) continue
    const list = groups.get(attempt.chapter) ?? []
    list.push(attempt)
    groups.set(attempt.chapter, list)
  }
  return [...groups.entries()]
    .map(([chapter, list]) => {
      const sorted = list.sort((a, b) => b.at - a.at)
      const recent = sorted.slice(0, RECENT_WINDOW)
      const awarded = recent.reduce((sum, a) => sum + a.awarded, 0)
      const max = recent.reduce((sum, a) => sum + a.max, 0)
      return {
        chapter, title: sorted[0].chapterTitle ?? `Chapter ${chapter}`, attempts: list.length,
        awarded, max, accuracy: max ? awarded / max : 0, lastAt: sorted[0].at,
      }
    })
    .sort((a, b) => a.chapter - b.chapter)
}

export function weakChapters(attempts: Attempt[], classLevel: number, subject: string): ChapterStat[] {
  return chapterStats(attempts, classLevel, subject)
    .filter((s) => s.attempts >= MIN_ATTEMPTS && s.accuracy < WEAK_THRESHOLD)
    .sort((a, b) => a.accuracy - b.accuracy)
}

export function weakTopics(attempts: Attempt[], classLevel: number, subject: string) {
  const groups = new Map<string, { topic: string; chapter: number | null; attempts: number; awarded: number; max: number }>()
  for (const a of attempts) {
    if (a.classLevel !== classLevel || a.subject !== subject || !a.topic || a.max <= 0) continue
    const entry = groups.get(a.topic) ?? { topic: a.topic, chapter: a.chapter, attempts: 0, awarded: 0, max: 0 }
    entry.attempts += 1
    entry.awarded += a.awarded
    entry.max += a.max
    groups.set(a.topic, entry)
  }
  return [...groups.values()]
    .map((g) => ({ ...g, accuracy: g.awarded / g.max }))
    .filter((g) => g.attempts >= 2 && g.accuracy < WEAK_THRESHOLD)
    .sort((a, b) => a.accuracy - b.accuracy)
}

export function summary(attempts: Attempt[]) {
  const objective = attempts.filter((a) => a.correct !== null)
  const max = attempts.reduce((s, a) => s + a.max, 0)
  return {
    attempts: attempts.length,
    correct: objective.filter((a) => a.correct).length,
    incorrect: objective.filter((a) => !a.correct).length,
    accuracy: max ? attempts.reduce((s, a) => s + a.awarded, 0) / max : null,
  }
}

/** Questions whose latest attempt earned less than the threshold. */
export function toRevisit(attempts: Attempt[], classLevel: number, subject: string): Attempt[] {
  const latest = new Map<string, Attempt>()
  for (const a of attempts) {
    if (a.classLevel !== classLevel || a.subject !== subject) continue
    const current = latest.get(a.questionKey)
    if (!current || a.at > current.at) latest.set(a.questionKey, a)
  }
  return [...latest.values()]
    .filter((a) => a.max > 0 && a.awarded / a.max < WEAK_THRESHOLD)
    .sort((a, b) => b.at - a.at)
}

/** A saved mock exam does not name its subject, but each of its questions does. */
export const examSubject = (exam: MockExam): string | undefined =>
  exam.sections.flatMap((section) => section.items)[0]?.question.subject
