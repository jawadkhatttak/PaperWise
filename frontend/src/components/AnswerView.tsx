/** One answer in the conversation: the text, its textbook pages and the matching exam questions. */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { ClassLevel, QAResponse, Question } from '../api/types'
import { CitationList } from './Citations'
import { Markdown } from './Markdown'
import { QuestionCard } from './QuestionCard'
import { Badge, Button, Card, Notice } from './ui'

const LABELS: Record<QAResponse['mode'], string> = {
  ai: 'Answer from your textbook',
  ai_tutor: 'AI answer',
  textbook_extract: 'Textbook passages (not a written answer)',
  none: '',
}

const FIRST_SHOWN = 3

function pagesOf(response: QAResponse): string {
  const pages = new Set(response.citations.flatMap((c) => [c.page_start, c.page_end]))
  return [...pages].sort((a, b) => a - b).join(', ')
}

function PastQuestions({ questions, asked }: { questions: Question[]; asked: string }) {
  const [all, setAll] = useState(false)
  const shown = all ? questions : questions.slice(0, FIRST_SHOWN)
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">From past and model papers</h2>
      {shown.map((q) => <QuestionCard key={q.key} question={q} />)}
      <div className="flex flex-wrap items-center gap-4">
        {questions.length > FIRST_SHOWN && (
          <Button variant="secondary" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show ${questions.length - FIRST_SHOWN} more`}</Button>
        )}
        <Link className="text-sm font-medium text-brand-800 underline" to={`/papers?q=${encodeURIComponent(asked.slice(0, 1000))}`}>
          Search all papers for this
        </Link>
      </div>
    </section>
  )
}

function Sources({ response, first }: { response: QAResponse; first: boolean }) {
  const { citations, other_passages: others } = response
  if (!first) {
    return citations.length > 0 ? (
      <details>
        <summary className="text-sm font-medium text-brand-800">Textbook pages used: {pagesOf(response)}</summary>
        <CitationList citations={citations} title="" />
      </details>
    ) : null
  }
  // An answer that cites nothing still shows the pages that were found, clearly marked as such.
  const unused = citations.length === 0
  return (
    <>
      <CitationList citations={citations} title="Sources in your textbook" />
      {others.length > 0 && unused && (
        <CitationList citations={others.slice(0, 3)} title="Related pages in your textbook (the answer above was not taken from them)" />
      )}
      {others.length > 0 && !unused && (
        <details>
          <summary className="text-sm font-medium text-brand-800">Other passages searched</summary>
          <CitationList citations={others} title="" />
        </details>
      )}
    </>
  )
}

export function AnswerView({ response, asked, first, seen, onSwitchClass }: {
  response: QAResponse
  asked: string
  /** The first answer shows its sources openly; follow-ups keep the conversation compact. */
  first: boolean
  /** Exam questions already listed higher up in the conversation. */
  seen: Set<string>
  onSwitchClass: (level: ClassLevel) => void
}) {
  const answered = response.status !== 'insufficient'
  // Anything not purely from the textbook is flagged prominently.
  const tone = response.mode === 'ai' ? 'info' : 'warn'
  const questions = response.past_questions.filter((q) => !seen.has(q.key))
  const better = response.other_class
  return (
    <div className="space-y-3">
      {better && (
        <Notice tone="warn">
          <span className="flex flex-wrap items-center justify-between gap-2">
            <span>The Class {better.class_level} book covers this better (Chapter {better.chapter_number}: {better.chapter_title}).</span>
            <Button variant="secondary" onClick={() => onSwitchClass(better.class_level)}>Ask again in Class {better.class_level}</Button>
          </span>
        </Notice>
      )}
      {response.calculation.map((s) => (
        <Card key={s.formula_id + s.answers.map((a) => a.value).join()}>
          <h2 className="font-semibold">Calculation: {s.title}</h2>
          <p className="mb-2 text-sm text-slate-600">Worked out by PaperWise's calculator from the numbers in your question.</p>
          <ol className="list-decimal pl-5 text-sm">{s.steps.map((step, i) => <li key={i}>{step}</li>)}</ol>
          <p className="mt-2 font-semibold">{s.answers.map((a) => `${a.label} = ${Number(a.value.toFixed(3))} ${a.unit}`).join(' · ')}</p>
        </Card>
      ))}

      <Card className="space-y-3">
        {answered && <Badge tone={response.mode === 'ai' ? 'brand' : 'warn'}>{LABELS[response.mode]}</Badge>}
        {response.notices.map((n) => <Notice key={n} tone={tone}>{n}</Notice>)}
        {answered && <Markdown text={response.answer} />}
        <Sources response={response} first={first || !answered} />
      </Card>

      {response.marking_scheme && (
        <Card>
          <h2 className="font-semibold">Official marking points for a matching model-paper question</h2>
          <p className="mb-2 text-sm text-slate-600">
            “{response.marking_scheme.question}” ({response.marking_scheme.marks} marks, model paper {response.marking_scheme.year})
          </p>
          <ul className="space-y-1 text-sm">
            {response.marking_scheme.points.map((p, i) => <li key={i}><strong>{p.marks} mark{p.marks === 1 ? '' : 's'}:</strong> {p.expected}</li>)}
          </ul>
        </Card>
      )}

      {questions.length > 0 && <PastQuestions questions={questions} asked={asked} />}
      {first && answered && response.past_questions.length === 0 && (
        <p className="text-sm text-slate-600">No closely matching question was found in the loaded past and model papers.</p>
      )}
    </div>
  )
}
