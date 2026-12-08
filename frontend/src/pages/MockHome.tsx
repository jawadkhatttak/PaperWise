import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { MockTemplate } from '../api/types'
import { DocumentToggles } from '../components/DocumentPreview'
import { useLoad, useStore } from '../components/hooks'
import { Badge, Button, Card, Empty, Notice, PageTitle, Spinner } from '../components/ui'
import { useScope } from '../context/AppContext'
import { put, remove } from '../storage/db'
import { examSubject } from '../storage/progress'

export function MockHome() {
  const { scope } = useScope()
  const navigate = useNavigate()
  const { data, error, loading } = useLoad(api.mockTemplates, [])
  const { records } = useStore('mocks')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const templates = data?.filter((t) => t.class_level === scope.class_level && t.subject === scope.subject) ?? []
  const history = records
    .filter((r) => r.exam.class_level === scope.class_level && examSubject(r.exam) === scope.subject)
    .sort((a, b) => b.startedAt - a.startedAt)

  async function start(template: MockTemplate) {
    setBusy(true)
    setProblem('')
    try {
      const exam = await api.createMock(template.key)
      const now = Date.now()
      await put('mocks', { id: exam.id, startedAt: now, endsAt: now + exam.duration_minutes * 60_000, updatedAt: now, exam, answers: {}, result: null })
      navigate(`/mock/${exam.id}`)
    } catch (e) {
      setProblem((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageTitle title="Mock Exams" subtitle="A timed paper following the board's marks distribution." />
      {loading && <Spinner />}
      {error && <Notice tone="error">{error}</Notice>}
      {problem && <Notice tone="error">{problem}</Notice>}
      {data && !templates.length && <Empty>No exam pattern is configured for this class.</Empty>}
      {templates.map((t) => (
        <Card key={t.key} className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{t.name}</h2>
            <Badge tone={t.verified ? 'good' : 'warn'}>{t.verified ? 'Pattern from official documents' : 'Unverified pattern'}</Badge>
          </div>
          <p className="text-sm text-slate-600">{t.total_marks} marks · {Math.floor(t.duration_minutes / 60)} hours {t.duration_minutes % 60 ? `${t.duration_minutes % 60} minutes` : ''}</p>
          <ul className="list-disc pl-5 text-sm">
            {t.sections.map((s) => <li key={s.code}>Section {s.code}: {s.title} — answer {s.attempt} of {s.set}, {s.marks_each} {s.marks_each === 1 ? 'mark' : 'marks'} each</li>)}
          </ul>
          <p className="text-xs text-slate-500">{t.verification_note}</p>
          {t.source_document_id && (
            <div className="flex flex-wrap gap-3">
              <DocumentToggles documents={[{ id: t.source_document_id, label: 'specification' }]} />
            </div>
          )}
          <Button onClick={() => void start(t)} disabled={busy}>{busy ? 'Preparing…' : 'Start exam'}</Button>
        </Card>
      ))}
      {history.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">Your mock exams</h2>
          <ul className="divide-y divide-slate-100">
            {history.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <span>{new Date(r.startedAt).toLocaleString()} · {r.result ? `${r.result.total_awarded} / ${r.result.total_marks} marks` : r.endsAt > Date.now() ? 'in progress' : 'time ended, not submitted'}</span>
                <span className="flex gap-3">
                  <Link className="font-medium text-brand-800 underline" to={`/mock/${r.id}`}>{r.result ? 'Review' : 'Continue'}</Link>
                  <button type="button" className="text-red-700 underline" onClick={() => window.confirm('Delete this exam record?') && void remove('mocks', r.id)}>Delete</button>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}
