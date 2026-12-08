import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { MockItemResult } from '../api/types'
import { AnswerInput } from '../components/AnswerInput'
import { EvaluationView } from '../components/EvaluationView'
import { BookmarkButton, OriginalPapers, QuestionMeta } from '../components/QuestionCard'
import { Badge, Button, Card, Meter, Notice, Spinner } from '../components/ui'
import { useApp } from '../context/AppContext'
import { attemptFrom, get, put, type MockRecord } from '../storage/db'

export function formatRemaining(milliseconds: number): string {
  const total = Math.max(0, Math.ceil(milliseconds / 1000))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  return `${hours}:${String(minutes).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

const itemUid = (record: MockRecord, itemId: number) => `${record.id}:${itemId}`

async function saveAttempt(record: MockRecord, r: MockItemResult, awarded: number) {
  const attempt = attemptFrom(r.question, 'mock', awarded, r.max_marks, r.method === 'mcq' || r.method === 'numerical' ? r.correct : null, r.method)
  attempt.uid = itemUid(record, r.item_id)
  await put('attempts', attempt)
}

function Results({ record, onChange }: { record: MockRecord; onChange: (r: MockRecord) => void }) {
  const result = record.result!
  const [self, setSelf] = useState<Record<number, number>>({})
  const selfTotal = Object.entries(self).reduce((sum, [id, marks]) => {
    const item = result.sections.flatMap((s) => s.results).find((r) => r.item_id === Number(id))
    return sum + (item?.counted ? marks : 0)
  }, 0)

  useEffect(() => {
    // Restore self-awarded marks saved earlier.
    void Promise.all(result.sections.flatMap((s) => s.results).filter((r) => r.marks_awarded === null)
      .map(async (r) => [r.item_id, (await get('attempts', itemUid(record, r.item_id)))?.awarded] as const))
      .then((pairs) => setSelf(Object.fromEntries(pairs.filter(([, v]) => v !== undefined)) as Record<number, number>))
  }, [record.id]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <h1 className="text-xl font-semibold">Results: {result.name}</h1>
        <p className="text-3xl font-semibold">{result.total_awarded + selfTotal} <span className="text-lg text-slate-500">/ {result.total_marks} marks</span></p>
        <Meter value={(result.total_awarded + selfTotal) / result.total_marks} label="Total score" />
        {result.pending_self_marking > 0 && <Notice tone="warn">Some answers need you to award marks yourself. Do that below and the total updates.</Notice>}
        <p className="text-sm text-slate-600">{result.notice}</p>
        <table className="w-full text-left text-sm">
          <thead><tr className="border-b border-slate-300"><th className="py-1">Section</th><th>Attempted</th><th className="text-right">Marks</th></tr></thead>
          <tbody>{result.sections.map((s) => (
            <tr key={s.code} className="border-b border-slate-100"><td className="py-1">{s.code}: {s.title}</td><td>{s.attempted} (needed {s.required})</td>
              <td className="text-right tabular-nums">{s.awarded + s.results.filter((r) => r.counted).reduce((t, r) => t + (r.marks_awarded === null ? self[r.item_id] ?? 0 : 0), 0)} / {s.maximum}</td></tr>
          ))}</tbody>
        </table>
        {result.chapters.length > 0 && (
          <div>
            <h2 className="mb-1 font-semibold">By chapter (marked answers)</h2>
            <ul className="space-y-1 text-sm">{result.chapters.map((c) => (
              <li key={c.chapter} className="flex items-center gap-3"><span className="w-24">Chapter {c.chapter}</span><Meter value={c.available ? c.awarded / c.available : 0} label={`Chapter ${c.chapter}`} /><span className="w-20 text-right tabular-nums">{c.awarded} / {c.available}</span></li>
            ))}</ul>
          </div>
        )}
        <Link to="/mock" className="inline-block font-medium text-brand-800 underline">Back to mock exams</Link>
      </Card>
      {result.sections.map((s) => (
        <section key={s.code} className="space-y-2">
          <h2 className="font-semibold">Section {s.code}: corrections and explanations</h2>
          {s.results.map((r) => (
            <Card key={r.item_id}>
              <QuestionMeta question={r.question} />
              <p className="mt-2 font-medium">Q{r.group}{r.part ? ` (${r.part})` : ''}. {r.question.text}</p>
              {r.extra_attempt && <div className="mt-1"><Badge tone="warn">Extra attempt — not counted</Badge></div>}
              <p className="mt-1 whitespace-pre-line text-sm"><span className="text-slate-500">Your answer: </span>{r.answer ? (r.question.options ? `${r.answer}. ${r.question.options['ABCD'.indexOf(r.answer)] ?? ''}` : r.answer) : 'not answered'}</p>
              <details><summary className="cursor-pointer text-sm font-medium text-brand-800">Show marking and explanation</summary>
                <EvaluationView result={r} selfMarks={self[r.item_id]} onSelfMark={(marks) => {
                  setSelf((v) => ({ ...v, [r.item_id]: marks }))
                  void saveAttempt(record, r, marks).then(() => onChange({ ...record }))
                }} />
              </details>
              <div className="mt-2 flex flex-wrap items-center gap-4">
                <BookmarkButton question={r.question} />
                <OriginalPapers question={r.question} />
              </div>
            </Card>
          ))}
        </section>
      ))}
    </div>
  )
}

export function MockExamPage() {
  const { id = '' } = useParams()
  const { meta } = useApp()
  const [record, setRecord] = useState<MockRecord | null | undefined>(undefined)
  const [current, setCurrent] = useState(0)
  const [now, setNow] = useState(Date.now())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [useAi, setUseAi] = useState(false)
  const latest = useRef<MockRecord | null>(null)
  const submitting = useRef(false)

  useEffect(() => {
    get('mocks', id).then((r) => { latest.current = r ?? null; setRecord(r ?? null) }).catch(() => setRecord(null))
  }, [id])

  const submit = useCallback(async () => {
    const snapshot = latest.current
    if (!snapshot || snapshot.result || submitting.current) return
    submitting.current = true
    setBusy(true)
    setError('')
    try {
      const result = await api.submitMock(snapshot.id, snapshot.answers, useAi)
      const finished = { ...snapshot, result, updatedAt: Date.now() }
      latest.current = finished
      await put('mocks', finished)
      for (const section of result.sections) {
        for (const r of section.results) {
          if (r.counted && r.marks_awarded !== null) await saveAttempt(finished, r, r.marks_awarded)
        }
      }
      setRecord(finished)
      window.scrollTo(0, 0)
    } catch (e) {
      setError(`${(e as Error).message} Your answers are saved; try submitting again.`)
    } finally {
      submitting.current = false
      setBusy(false)
    }
  }, [useAi])

  const running = !!record && !record.result
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])

  const remaining = record ? record.endsAt - now : 0
  const expired = running && remaining <= 0
  const autoSubmitted = useRef(false)
  useEffect(() => {
    if (expired && !autoSubmitted.current) {
      autoSubmitted.current = true
      void submit()
    }
  }, [expired, submit])

  if (record === undefined) return <Spinner />
  if (record === null) return <Notice tone="error">This exam is not saved in this browser. <Link className="underline" to="/mock">Start a new one</Link>.</Notice>
  if (record.result) return <Results record={record} onChange={setRecord} />

  const items = record.exam.sections.flatMap((section) => section.items.map((item) => ({ ...item, section })))
  const item = items[Math.min(current, items.length - 1)]
  const answered = items.filter((i) => record.answers[i.item_id]?.trim()).length

  function answer(value: string) {
    if (expired || !latest.current) return
    const next = { ...latest.current, answers: { ...latest.current.answers, [item.item_id]: value }, updatedAt: Date.now() }
    latest.current = next
    setRecord(next)
    put('mocks', next).catch(() => setError('Your browser would not save this answer.'))
  }

  return (
    <div className="space-y-3">
      {/* Flush with the top edge and solid, so questions scroll away underneath instead of showing above it. */}
      <div className="sticky top-0 z-10 -mx-4 -mt-6 flex flex-wrap items-center justify-between gap-2 border-b border-slate-300 bg-white px-4 py-3 shadow-sm md:-mx-8 md:-mt-8 md:px-8">
        <span role="timer" className={`text-xl font-semibold tabular-nums ${remaining < 5 * 60_000 ? 'text-red-700' : ''}`}>{formatRemaining(remaining)}</span>
        <span className="text-sm text-slate-600">{answered} of {items.length} answered</span>
        <span className="flex items-center gap-3">
          {meta?.ai.configured && <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />AI marking</label>}
          <Button disabled={busy} onClick={() => window.confirm(`Submit the exam? ${answered} of ${items.length} questions have answers.`) && void submit()}>Submit exam</Button>
        </span>
      </div>
      {record.exam.warnings.length > 0 && (
        <details className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm"><summary className="cursor-pointer">This paper differs slightly from the pattern ({record.exam.warnings.length})</summary>
          <ul className="list-disc pl-5">{record.exam.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </details>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {expired && !busy && <div className="space-y-2"><Notice tone="warn">Time is over.</Notice><Button onClick={() => void submit()}>Submit now</Button></div>}
      {busy ? <Spinner label="Marking your paper…" /> : (
        <>
          <nav aria-label="Questions" className="space-y-2">
            {record.exam.sections.map((section) => (
              <div key={section.code} className="flex flex-wrap items-center gap-1.5">
                <span className="w-20 text-sm font-medium">Section {section.code}</span>
                {section.items.map((i) => {
                  const position = items.findIndex((x) => x.item_id === i.item_id)
                  const filled = !!record.answers[i.item_id]?.trim()
                  return (
                    <button key={i.item_id} type="button" onClick={() => setCurrent(position)} aria-current={position === current}
                      aria-label={`Question ${i.group}${i.part ?? ''}, ${filled ? 'answered' : 'not answered'}`}
                      className={`h-8 min-w-8 rounded border px-1 text-sm ${position === current ? 'ring-2 ring-brand-700' : ''} ${filled ? 'border-brand-700 bg-brand-700 text-white' : 'border-slate-300 bg-white'}`}>
                      {i.group}{i.part ?? ''}
                    </button>
                  )
                })}
              </div>
            ))}
          </nav>
          <Card>
            <p className="text-sm text-slate-600">Section {item.section.code}: attempt {item.section.attempt} of {item.section.set}. This {item.part ? 'part' : 'question'} carries {item.marks} {item.marks === 1 ? 'mark' : 'marks'}.</p>
            <p className="mt-2 whitespace-pre-line font-medium">Q{item.group}{item.part ? ` (${item.part})` : ''}. {item.question.text}</p>
            <AnswerInput question={item.question} value={record.answers[item.item_id] ?? ''} onChange={answer} disabled={expired} />
            <div className="mt-3 flex flex-wrap justify-between gap-2">
              <Button variant="secondary" disabled={current === 0} onClick={() => setCurrent(current - 1)}>Previous</Button>
              {record.answers[item.item_id] && <Button variant="quiet" onClick={() => answer('')}>Clear answer</Button>}
              <Button variant="secondary" disabled={current >= items.length - 1} onClick={() => setCurrent(current + 1)}>Next</Button>
            </div>
          </Card>
        </>
      )}
    </div>
  )
}
