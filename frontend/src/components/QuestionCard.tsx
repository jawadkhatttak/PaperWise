import { useState, type ReactNode } from 'react'
import type { Question } from '../api/types'
import { get, put, toggleBookmark, newId } from '../storage/db'
import { documentsBeforeAnswer, paperDocuments } from './documents'
import { DocumentToggles } from './DocumentPreview'
import { useStore } from './hooks'
import { Badge } from './ui'

const SOURCE_TONE = { past_paper: 'brand', model_paper: 'good', textbook_exercise: 'neutral', ai_generated: 'warn' } as const

export function sourceLine(q: Question): string {
  const parts: string[] = []
  if (q.board) parts.push(q.board)
  if (q.year) parts.push(String(q.year))
  if (q.exam_type && !['unspecified', 'model'].includes(q.exam_type)) parts.push(q.exam_type)
  if (q.session) parts.push(q.session.replace(/-/g, ' '))
  if (q.section) parts.push(`Section ${q.section}`)
  if (q.number) parts.push(`Q ${q.number}`)
  return parts.join(' · ')
}

export function QuestionMeta({ question }: { question: Question }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
      <Badge tone={SOURCE_TONE[question.source_type]}>{question.source_label}</Badge>
      <span>{sourceLine(question)}</span>
      {question.marks !== null && <Badge>{question.marks} {question.marks === 1 ? 'mark' : 'marks'}</Badge>}
      {question.chapter !== null && <Badge>Ch {question.chapter}{question.chapter_title ? `: ${question.chapter_title}` : ''}</Badge>}
      {question.flagged && <Badge tone="warn">Needs checking</Badge>}
      {question.verified && <Badge tone="good">Checked</Badge>}
    </div>
  )
}

export function BookmarkButton({ question }: { question: Question }) {
  const { records } = useStore('bookmarks')
  const saved = records.some((b) => b.key === question.key)
  return (
    <button type="button" aria-pressed={saved} onClick={() => void toggleBookmark(question)} className="text-sm font-medium text-brand-800 underline">
      {saved ? '★ Saved' : '☆ Save'}
    </button>
  )
}

export function AddToList({ question }: { question: Question }) {
  const { records } = useStore('lists')
  const [message, setMessage] = useState('')

  async function add(id: string) {
    if (!id) return
    const now = Date.now()
    if (id === 'new') {
      const name = window.prompt('Name of the new revision list')?.trim()
      if (!name) return
      await put('lists', { id: newId(), name: name.slice(0, 80), questionKeys: [question.key], createdAt: now, updatedAt: now })
      setMessage(`Added to ${name}`)
    } else {
      const list = records.find((l) => l.id === id)
      if (!list) return
      await put('lists', { ...list, questionKeys: [...new Set([...list.questionKeys, question.key])], updatedAt: now })
      setMessage(`Added to ${list.name}`)
    }
    // Saved lists show question text from bookmarks when the server is offline.
    if (!(await get('bookmarks', question.key))) await toggleBookmark(question)
  }

  return (
    <span className="flex items-center gap-2 text-sm">
      <select aria-label="Add to a revision list" className="rounded border border-slate-300 bg-white px-2 py-1" value="" onChange={(e) => void add(e.target.value)}>
        <option value="">Add to list…</option>
        {records.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        <option value="new">New list…</option>
      </select>
      {message && <span role="status" className="text-green-700">{message}</span>}
    </span>
  )
}

export function OriginalPapers({ question }: { question: Question }) {
  return <DocumentToggles documents={paperDocuments(question)} />
}

interface QuestionCardProps {
  question: Question
  /** Shown between the question and its buttons. */
  answerArea?: ReactNode
  /** Extra buttons or details after the standard ones. */
  children?: ReactNode
  showOptions?: boolean
  /** In practice, hide what would give the answer away until the student has answered. */
  beforeAnswer?: boolean
}

export function QuestionCard({ question, answerArea, children, showOptions = true, beforeAnswer = false }: QuestionCardProps) {
  const shown = beforeAnswer ? { ...question, document_ids: documentsBeforeAnswer(question) } : question
  const withheld = beforeAnswer && question.type === 'mcq' && question.document_ids.length > 0
  return (
    <article className="rounded-xl border border-slate-200 bg-white p-4">
      <QuestionMeta question={question} />
      <p className="mt-2 whitespace-pre-line font-medium">{question.text}</p>
      {showOptions && question.options && (
        <ol className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
          {question.options.map((o, i) => <li key={i}><span className="font-semibold">{'ABCD'[i]}.</span> {o}</li>)}
        </ol>
      )}
      {answerArea}
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <BookmarkButton question={question} />
        <AddToList question={question} />
        <OriginalPapers question={shown} />
        {withheld && <span className="text-sm text-slate-500">The original paper opens after you check your answer.</span>}
        {children}
      </div>
    </article>
  )
}
