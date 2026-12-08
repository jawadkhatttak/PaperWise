/** Guest progress lives only in this browser (IndexedDB). There are no accounts. */
import { openDB, type DBSchema, type IDBPDatabase } from 'idb'
import type { ClassLevel, MockExam, MockResult, Question, QuestionType } from '../api/types'
import type { Turn } from './chat'

export interface Attempt {
  uid: string
  at: number
  questionKey: string
  questionText: string
  classLevel: ClassLevel
  subject: string
  chapter: number | null
  chapterTitle: string | null
  topic: string | null
  type: QuestionType
  mode: string
  awarded: number
  max: number
  correct: boolean | null
  method: string
}

export interface Bookmark {
  key: string
  addedAt: number
  question: Question
}

export interface RevisionList {
  id: string
  name: string
  questionKeys: string[]
  createdAt: number
  updatedAt: number
}

export interface MockRecord {
  id: string
  startedAt: number
  endsAt: number
  updatedAt: number
  exam: MockExam
  answers: Record<number, string>
  result: MockResult | null
}

export interface HistoryEvent {
  uid: string
  at: number
  kind: 'ask' | 'revise'
  classLevel: ClassLevel
  subject: string
  text: string
  detail: string
  /** The questions and answers of an Ask AI conversation. */
  chat?: Turn[]
}

export interface Stores {
  attempts: Attempt
  bookmarks: Bookmark
  lists: RevisionList
  mocks: MockRecord
  history: HistoryEvent
}

export type StoreName = keyof Stores

export const KEY_FIELD: Record<StoreName, string> = {
  attempts: 'uid', bookmarks: 'key', lists: 'id', mocks: 'id', history: 'uid',
}

interface Schema extends DBSchema {
  attempts: { key: string; value: Attempt }
  bookmarks: { key: string; value: Bookmark }
  lists: { key: string; value: RevisionList }
  mocks: { key: string; value: MockRecord }
  history: { key: string; value: HistoryEvent }
}

export const STORE_NAMES = Object.keys(KEY_FIELD) as StoreName[]

let connection: Promise<IDBPDatabase<Schema>> | null = null

function database() {
  connection ??= openDB<Schema>('paperwise', 1, {
    upgrade(db) {
      for (const name of STORE_NAMES) db.createObjectStore(name, { keyPath: KEY_FIELD[name] })
    },
  })
  return connection
}

type Listener = () => void
const listeners = new Set<Listener>()

/** Pages subscribe so counts refresh after any change. */
export function onProgressChange(listener: Listener): () => void {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

const changed = () => listeners.forEach((listener) => listener())

export async function getAll<N extends StoreName>(store: N): Promise<Stores[N][]> {
  return (await (await database()).getAll(store)) as Stores[N][]
}

export async function get<N extends StoreName>(store: N, key: string): Promise<Stores[N] | undefined> {
  return (await (await database()).get(store, key)) as Stores[N] | undefined
}

export async function put<N extends StoreName>(store: N, value: Stores[N]): Promise<void> {
  await (await database()).put(store, value as never)
  changed()
}

export async function remove(store: StoreName, key: string): Promise<void> {
  await (await database()).delete(store, key)
  changed()
}

/** Write several records, optionally clearing first, in one transaction. */
export async function writeAll(data: { [N in StoreName]: Stores[N][] }, replace: boolean): Promise<void> {
  const db = await database()
  const tx = db.transaction(STORE_NAMES, 'readwrite')
  for (const name of STORE_NAMES) {
    const store = tx.objectStore(name)
    if (replace) await store.clear()
    for (const record of data[name]) await store.put(record as never)
  }
  await tx.done
  changed()
}

export async function clearAll(): Promise<void> {
  await writeAll({ attempts: [], bookmarks: [], lists: [], mocks: [], history: [] }, true)
}

export const newId = () => crypto.randomUUID()

export function attemptFrom(question: Question, mode: string, awarded: number, max: number, correct: boolean | null, method: string): Attempt {
  return {
    uid: newId(), at: Date.now(), questionKey: question.key, questionText: question.text,
    classLevel: question.class_level, subject: question.subject, chapter: question.chapter,
    chapterTitle: question.chapter_title, topic: question.topic, type: question.type, mode, awarded, max, correct, method,
  }
}

export async function toggleBookmark(question: Question): Promise<boolean> {
  if (await get('bookmarks', question.key)) {
    await remove('bookmarks', question.key)
    return false
  }
  await put('bookmarks', { key: question.key, addedAt: Date.now(), question })
  return true
}
