import { useState } from 'react'
import type { Citation } from '../api/types'
import { isTextbookPageOpen, usePreview } from './preview'

export const pageLabel = (c: Citation) => (c.page_start === c.page_end ? `page ${c.page_start}` : `pages ${c.page_start}–${c.page_end}`)

export function CitationCard({ citation, anchor }: { citation: Citation; anchor?: string }) {
  const [open, setOpen] = useState(false)
  const { target, open: openPage, close } = usePreview()
  const title = `${citation.book_title}${citation.academic_year ? ` (${citation.academic_year})` : ''}`
  const pages = Array.from({ length: citation.page_end - citation.page_start + 1 }, (_, i) => citation.page_start + i)
  return (
    <li id={anchor} className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="rounded bg-brand-100 px-1.5 font-semibold text-brand-800">{citation.ref}</span>
        <span className="font-medium">{citation.book_title}</span>
        {citation.academic_year && <span className="text-slate-500">({citation.academic_year})</span>}
      </div>
      <p className="mt-1 text-slate-700">
        Class {citation.class_level} {citation.subject} · Chapter {citation.chapter_number}: {citation.chapter_title}
        {citation.section && <> · {citation.section}</>} · <strong>{pageLabel(citation)}</strong>
      </p>
      <div className="mt-2 flex flex-wrap gap-3">
        <button type="button" className="font-medium text-brand-800 underline" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Hide textbook text' : 'Show textbook text'}
        </button>
        {pages.map((p) => {
          const shown = isTextbookPageOpen(target, citation.textbook_id, p)
          return (
            <button key={p} type="button" className="font-medium text-brand-800 underline" aria-expanded={shown}
              onClick={() => shown ? close() : openPage({ kind: 'textbook', textbookId: citation.textbook_id, title, first: citation.page_start, last: citation.page_end, page: p })}>
              {shown ? `Close page ${p}` : `View page ${p}`}
            </button>
          )
        })}
      </div>
      {open && (
        <blockquote className="mt-2 border-l-4 border-brand-100 pl-3 text-slate-600">
          {citation.excerpt}
          <span className="mt-1 block text-xs text-slate-500">Text read from a scan; small errors are possible. The page image is the reference.</span>
        </blockquote>
      )}
    </li>
  )
}

export function CitationList({ citations, title = 'Sources in your textbook', idPrefix }: { citations: Citation[]; title?: string; idPrefix?: string }) {
  if (!citations.length) return null
  return (
    <section className="mt-4">
      <h3 className="mb-2 text-sm font-semibold text-slate-700">{title}</h3>
      <ul className="space-y-2">
        {citations.map((c) => <CitationCard key={c.ref} citation={c} anchor={idPrefix ? `${idPrefix}-${c.ref}` : undefined} />)}
      </ul>
    </section>
  )
}
