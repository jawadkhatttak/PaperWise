import { describe, expect, it } from 'vitest'
import { documentsBeforeAnswer, paperDocuments } from '../components/documents'

describe('original paper files', () => {
  const past = { document_ids: [11, 12], source_type: 'past_paper' as const }

  it('shows only the sheet the question is printed on', () => {
    expect(paperDocuments({ ...past, section: 'A' })).toEqual([{ id: 11, label: 'original paper' }])
    expect(paperDocuments({ ...past, section: 'B' })).toEqual([{ id: 12, label: 'original paper' }])
    expect(paperDocuments({ ...past, section: 'C' })).toEqual([{ id: 12, label: 'original paper' }])
  })

  it('shows a single-file paper as it is', () => {
    expect(paperDocuments({ document_ids: [5], source_type: 'past_paper', section: 'A' })).toEqual([{ id: 5, label: 'original paper' }])
    expect(paperDocuments({ document_ids: [], source_type: 'textbook_exercise', section: null })).toEqual([])
  })

  it('keeps a model paper and its marking scheme apart', () => {
    expect(paperDocuments({ document_ids: [7, 8], source_type: 'model_paper', section: 'B' }).map((d) => d.label))
      .toEqual(['original paper', 'marking scheme'])
  })

  it('withholds originals of multiple choice questions, and marking schemes, until answered', () => {
    const past = { document_ids: [11, 12], source_type: 'past_paper' as const, section: 'A' }
    expect(documentsBeforeAnswer({ ...past, type: 'mcq' })).toEqual([])
    expect(documentsBeforeAnswer({ ...past, section: 'B', type: 'short' })).toEqual([11, 12])
    expect(documentsBeforeAnswer({ document_ids: [7, 8], source_type: 'model_paper', section: 'B', type: 'long' })).toEqual([7])
  })
})
