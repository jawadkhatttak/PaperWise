import 'fake-indexeddb/auto'
import { beforeEach, describe, expect, it } from 'vitest'
import { clearAll, getAll, put, type Attempt, type RevisionList } from '../storage/db'
import { exportProgress, importProgress, parseProgressFile } from '../storage/transfer'

const attempt = (over: Partial<Attempt> = {}): Attempt => ({
  uid: 'a1', at: 1000, questionKey: 'chemistry-9-2022-unspecified-A-1', questionText: 'The oxidation state of Mn',
  classLevel: 9, subject: 'chemistry', chapter: 7, chapterTitle: 'Electrochemistry', topic: null, type: 'mcq',
  mode: 'chapter', awarded: 1, max: 1, correct: true, method: 'mcq', ...over,
})
const list = (over: Partial<RevisionList> = {}): RevisionList =>
  ({ id: 'l1', name: 'Before exam', questionKeys: ['k1'], createdAt: 1, updatedAt: 10, ...over })
const file = (data: unknown, version = 1, app = 'paperwise') => JSON.stringify({ app, version, data })

beforeEach(() => clearAll())

describe('progress export and import', () => {
  it('round-trips stores into an empty browser', async () => {
    await put('attempts', attempt())
    await put('lists', list())
    await put('history', { uid: 'h1', at: 5, kind: 'ask', classLevel: 9, subject: 'chemistry', text: 'What is molarity?', detail: 'answered' })
    const exported = JSON.stringify(await exportProgress())
    await clearAll()

    const counts = await importProgress(parseProgressFile(exported), 'merge')

    expect(counts).toMatchObject({ attempts: 1, lists: 1, history: 1, bookmarks: 0, mocks: 0 })
    expect(await getAll('attempts')).toEqual([attempt()])
    expect(await getAll('lists')).toEqual([list()])
  })

  it('merge keeps local records and prefers the newer copy', async () => {
    await put('lists', list({ name: 'Newer local', updatedAt: 50 }))
    await put('attempts', attempt({ uid: 'local' }))
    const incoming = parseProgressFile(file({ lists: [list({ name: 'Older file', updatedAt: 20 })], attempts: [attempt({ uid: 'file' })] }))

    const counts = await importProgress(incoming, 'merge')

    expect(counts.lists).toBe(0)
    expect((await getAll('lists'))[0].name).toBe('Newer local')
    expect((await getAll('attempts')).map((a) => a.uid).sort()).toEqual(['file', 'local'])
  })

  it('importing the same file twice does not duplicate answers', async () => {
    await put('attempts', attempt())
    const exported = parseProgressFile(JSON.stringify(await exportProgress()))
    await importProgress(exported, 'merge')
    await importProgress(exported, 'merge')
    expect(await getAll('attempts')).toHaveLength(1)
  })

  it('replace removes records that are not in the file', async () => {
    await put('attempts', attempt({ uid: 'old' }))
    await importProgress(parseProgressFile(file({ attempts: [attempt({ uid: 'new' })] })), 'replace')
    expect((await getAll('attempts')).map((a) => a.uid)).toEqual(['new'])
  })

  it.each([
    ['not json', /not valid JSON/],
    [file({}, 1, 'other'), /not a PaperWise/],
    [file({}, 99), /version 99/],
    [file({ attempts: 'x' }), /damaged/],
    [file({ attempts: [{ uid: 'x', at: 'yesterday' }] }), /Nothing was imported/],
  ])('rejects a bad file: %s', (text, message) => {
    expect(() => parseProgressFile(text)).toThrow(message)
  })
})
