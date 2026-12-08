/** One question at a time: answer, check, record the attempt, move on or go back. */
import { useState } from 'react'
import { api } from '../api/client'
import type { Evaluation, Question } from '../api/types'
import { attemptFrom, put } from '../storage/db'
import { AnswerInput } from './AnswerInput'
import { EvaluationView } from './EvaluationView'
import { QuestionCard } from './QuestionCard'
import { Button, Card, Meter, Notice, Spinner } from './ui'

/** What the student has done with one question, kept so they can return to it. */
interface Entry {
  answer: string
  result: Evaluation | null
  selfMarks: number | null
  selfUid: string
}

const EMPTY: Entry = { answer: '', result: null, selfMarks: null, selfUid: '' }

export function PracticeRunner({ questions, mode, onFinish }: { questions: Question[]; mode: string; onFinish: () => void }) {
  const [index, setIndex] = useState(0)
  const [entries, setEntries] = useState<Record<number, Entry>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [scores, setScores] = useState<Record<number, { awarded: number; max: number }>>({})
  const [done, setDone] = useState(false)
  const question = questions[index]
  const { answer, result, selfMarks, selfUid } = entries[index] ?? EMPTY

  const update = (change: Partial<Entry>) =>
    setEntries((all) => ({ ...all, [index]: { ...(all[index] ?? EMPTY), ...change } }))

  async function record(awarded: number, evaluation: Evaluation, uidSeed: string | null) {
    const attempt = attemptFrom(question, mode, awarded, evaluation.max_marks,
      evaluation.method === 'mcq' || evaluation.method === 'numerical' ? evaluation.correct : null, evaluation.method)
    if (uidSeed) attempt.uid = uidSeed
    setScores((s) => ({ ...s, [question.id]: { awarded, max: evaluation.max_marks } }))
    try {
      await put('attempts', attempt)
    } catch {
      setError('Your browser would not save this attempt.')
    }
  }

  async function check() {
    setBusy(true)
    setError('')
    try {
      const evaluation = await api.evaluate(question.id, answer)
      update({ result: evaluation })
      if (evaluation.marks_awarded !== null) await record(evaluation.marks_awarded, evaluation, null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function selfMark(marks: number) {
    if (!result) return
    // Changing your mind updates the same attempt instead of adding another.
    const uid = selfUid || crypto.randomUUID()
    update({ selfMarks: marks, selfUid: uid })
    await record(marks, result, uid)
  }

  function go(to: number) {
    setError('')
    if (to >= questions.length) return setDone(true)
    setIndex(to)
  }

  if (done) {
    const list = Object.values(scores)
    const awarded = list.reduce((s, v) => s + v.awarded, 0)
    const max = list.reduce((s, v) => s + v.max, 0)
    return (
      <Card className="space-y-3">
        <h2 className="text-lg font-semibold">Session finished</h2>
        <p>{list.length} of {questions.length} questions marked.</p>
        {max > 0 && (<><p className="text-2xl font-semibold">{awarded} / {max} marks</p><Meter value={awarded / max} label="Session score" /></>)}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setDone(false)}>Back to the questions</Button>
          <Button onClick={onFinish}>New session</Button>
        </div>
      </Card>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between text-sm text-slate-600">
        <span>Question {index + 1} of {questions.length}</span>
        <button type="button" className="underline" onClick={onFinish}>End session</button>
      </div>
      <QuestionCard key={question.id} question={question} showOptions={false} beforeAnswer={!result} answerArea={
        <div>
          <AnswerInput question={question} value={answer} onChange={(value) => update({ answer: value })} disabled={result !== null || busy} />
          {error && <div className="mt-2"><Notice tone="error">{error}</Notice></div>}
          {busy && <Spinner label="Checking…" />}
          {result && <EvaluationView result={result} selfMarks={selfMarks} onSelfMark={(v) => void selfMark(v)} />}
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => go(index - 1)} disabled={busy || index === 0}>Previous</Button>
            {!result && <Button onClick={() => void check()} disabled={busy || (!answer.trim() && !question.self_mark)}>Check answer</Button>}
            <Button variant={result ? 'primary' : 'secondary'} onClick={() => go(index + 1)} disabled={busy}>
              {index + 1 >= questions.length ? 'Finish' : result ? 'Next question' : 'Skip'}
            </Button>
          </div>
        </div>
      } />
    </div>
  )
}
