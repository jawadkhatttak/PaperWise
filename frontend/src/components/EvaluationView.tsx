import type { Evaluation } from '../api/types'
import { CitationList } from './Citations'
import { Badge, Notice } from './ui'

const METHOD: Record<Evaluation['method'], string> = {
  mcq: 'Exact answer check',
  numerical: 'Calculation check',
  rubric: 'Marking points (automatic estimate)',
  'rubric+ai': 'Marking points (AI, cross-checked)',
  ai_estimate: 'Unofficial AI estimate',
  self_assessment: 'Self-assessment',
}

/**
 * Shows how marks were decided. When automatic marking is not possible, `selfMarks`
 * lets the student award their own marks.
 */
export function EvaluationView({ result, selfMarks, onSelfMark }: {
  result: Evaluation
  selfMarks?: number | null
  onSelfMark?: (marks: number) => void
}) {
  const pending = result.marks_awarded === null
  const tone = result.correct === true ? 'good' : result.correct === false ? 'bad' : 'neutral'
  return (
    <div className="mt-3 space-y-3 border-t border-slate-200 pt-3">
      <div className="flex flex-wrap items-center gap-2">
        {!pending && <span className="text-lg font-semibold">{result.marks_awarded} / {result.max_marks} marks</span>}
        {result.correct !== null && <Badge tone={tone}>{result.correct ? 'Correct' : 'Not correct'}</Badge>}
        <Badge>{METHOD[result.method]}</Badge>
        {result.official_scheme && <Badge tone="good">Official marking scheme</Badge>}
        {result.needs_check && <Badge tone="warn">Please double-check</Badge>}
      </div>
      <p className="text-sm text-slate-700">{result.feedback}</p>
      {result.correct_answer && <Notice tone="info"><strong>Answer:</strong> {result.correct_answer}</Notice>}
      {result.answer_note && <p className="text-sm text-amber-800">{result.answer_note}</p>}
      {result.breakdown.length > 0 && (
        <ul className="space-y-2">
          {result.breakdown.map((p, i) => (
            <li key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div className="flex justify-between gap-3">
                <strong>{p.label}</strong>
                <span className="whitespace-nowrap">{result.method === 'self_assessment' ? `${p.marks} marks` : `${p.awarded} / ${p.marks}`}</span>
              </div>
              <p className="text-slate-600">{p.reason}</p>
              <p className="mt-1"><span className="text-slate-500">Expected: </span>{p.expected}</p>
            </li>
          ))}
        </ul>
      )}
      {result.solution_steps.length > 0 && (
        <div className="text-sm">
          <h4 className="font-semibold">Worked solution</h4>
          <ol className="list-decimal pl-5">{result.solution_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
        </div>
      )}
      {pending && onSelfMark && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-medium">Give yourself marks out of {result.max_marks}:</span>
          {Array.from({ length: Math.floor(result.max_marks) + 1 }, (_, i) => (
            <button key={i} type="button" aria-pressed={selfMarks === i} onClick={() => onSelfMark(i)}
              className={`h-9 w-9 rounded-full border ${selfMarks === i ? 'border-brand-700 bg-brand-700 text-white' : 'border-slate-300 bg-white'}`}>
              {i}
            </button>
          ))}
        </div>
      )}
      <CitationList citations={result.references} title={result.method === 'mcq' ? 'Explanation: read this in your textbook' : 'Related textbook passages'} />
    </div>
  )
}
