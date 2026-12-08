/** Which original files to offer for a question. */
import type { Question } from '../api/types'

type Source = Pick<Question, 'document_ids' | 'source_type' | 'section'>

export function paperDocuments({ document_ids: ids, source_type: source, section }: Source): { id: number; label: string }[] {
  // A model paper's second file is its marking scheme.
  if (source === 'model_paper') return ids.map((id, i) => ({ id, label: i > 0 ? 'marking scheme' : 'original paper' }))
  if (ids.length <= 1) return ids.map((id) => ({ id, label: 'original paper' }))
  // Scanned past papers come as the objective sheet (Section A) followed by the subjective sheet.
  const id = section === 'A' ? ids[0] : ids[ids.length - 1]
  return [{ id, label: 'original paper' }]
}

/**
 * The files that may be opened before answering. Scanned sheets often have answer circles
 * filled in, so nothing is offered for multiple choice; a model paper's scheme is never offered.
 */
export function documentsBeforeAnswer({ document_ids: ids, source_type: source, type }: Source & Pick<Question, 'type'>): number[] {
  if (type === 'mcq') return []
  return source === 'model_paper' ? ids.slice(0, 1) : ids
}
