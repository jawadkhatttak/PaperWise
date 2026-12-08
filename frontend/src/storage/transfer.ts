/** Export and import of guest progress, so it can move between browsers without accounts. */
import { getAll, KEY_FIELD, STORE_NAMES, writeAll, type StoreName, type Stores } from './db'

export const EXPORT_VERSION = 1
export const MAX_IMPORT_BYTES = 20 * 1024 * 1024

export type ProgressData = { [N in StoreName]: Stores[N][] }

export interface ProgressFile {
  app: 'paperwise'
  version: number
  exportedAt: string
  data: ProgressData
}

export async function exportProgress(): Promise<ProgressFile> {
  const data = {} as ProgressData
  for (const name of STORE_NAMES) data[name] = (await getAll(name)) as never
  return { app: 'paperwise', version: EXPORT_VERSION, exportedAt: new Date().toISOString(), data }
}

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const isText = (v: unknown) => typeof v === 'string' && v.length > 0
const isNumber = (v: unknown) => typeof v === 'number' && Number.isFinite(v)

const ANSWER_LISTS = ['notices', 'citations', 'other_passages', 'calculation', 'past_questions']

/** A saved conversation must have everything the screen reads. */
const isChat = (v: unknown) => Array.isArray(v) && v.every((turn) => {
  if (!isObject(turn) || !isText(turn.id) || !isText(turn.text)) return false
  const answer = turn.response
  return answer === undefined || (isObject(answer) && typeof answer.answer === 'string' && isText(answer.status) &&
    ANSWER_LISTS.every((name) => Array.isArray(answer[name])))
})

const VALID: Record<StoreName, (r: Record<string, unknown>) => boolean> = {
  attempts: (r) => isNumber(r.at) && isText(r.questionKey) && isNumber(r.awarded) && isNumber(r.max) &&
    (r.classLevel === 9 || r.classLevel === 10) && isText(r.subject),
  bookmarks: (r) => isNumber(r.addedAt) && isObject(r.question) && isText(r.question.text),
  lists: (r) => isText(r.name) && Array.isArray(r.questionKeys) && r.questionKeys.every(isText) && isNumber(r.updatedAt),
  mocks: (r) => isNumber(r.startedAt) && isNumber(r.endsAt) && isObject(r.exam) && Array.isArray(r.exam.sections) && isObject(r.answers),
  history: (r) => isNumber(r.at) && isText(r.text) && (r.kind === 'ask' || r.kind === 'revise') &&
    (r.chat === undefined || isChat(r.chat)),
}

/** Parse and validate an export file. Throws with a message a student can act on. */
export function parseProgressFile(text: string): ProgressFile {
  if (text.length > MAX_IMPORT_BYTES) throw new Error('This file is too large to be a PaperWise export.')
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    throw new Error('This file is not valid JSON. Choose a file exported by PaperWise.')
  }
  if (!isObject(value) || value.app !== 'paperwise' || !isObject(value.data)) {
    throw new Error('This is not a PaperWise progress file.')
  }
  if (value.version !== EXPORT_VERSION) {
    throw new Error(`This file uses version ${String(value.version)}, which this copy of PaperWise cannot read.`)
  }
  const data = {} as ProgressData
  for (const name of STORE_NAMES) {
    const records = value.data[name] ?? []
    if (!Array.isArray(records)) throw new Error(`The "${name}" part of the file is damaged.`)
    for (const record of records) {
      if (!isObject(record) || !isText(record[KEY_FIELD[name]]) || !VALID[name](record)) {
        throw new Error(`The "${name}" part of the file contains a damaged record. Nothing was imported.`)
      }
    }
    data[name] = records as never
  }
  return { app: 'paperwise', version: EXPORT_VERSION, exportedAt: String(value.exportedAt ?? ''), data }
}

const timestamp = (r: unknown) => {
  const record = r as { updatedAt?: number; at?: number; addedAt?: number }
  return record.updatedAt ?? record.at ?? record.addedAt ?? 0
}

/** Merge keeps everything; when both sides have a record, the newer one wins. */
export async function importProgress(file: ProgressFile, mode: 'merge' | 'replace'): Promise<Record<StoreName, number>> {
  const toWrite = {} as ProgressData
  const counts = {} as Record<StoreName, number>
  for (const name of STORE_NAMES) {
    let incoming = file.data[name] as unknown[]
    if (mode === 'merge') {
      const field = KEY_FIELD[name]
      const existing = new Map((await getAll(name)).map((r) => [(r as unknown as Record<string, string>)[field], r]))
      incoming = incoming.filter((r) => {
        const current = existing.get((r as Record<string, string>)[field])
        return !current || timestamp(r) > timestamp(current)
      })
    }
    toWrite[name] = incoming as never
    counts[name] = incoming.length
  }
  await writeAll(toWrite, mode === 'replace')
  return counts
}
