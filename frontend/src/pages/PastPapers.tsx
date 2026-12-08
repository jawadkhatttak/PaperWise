import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { GroupedQuestions, Paper, Question } from '../api/types'
import { BarChart } from '../components/BarChart'
import { DocumentButton } from '../components/DocumentPreview'
import { useLoad } from '../components/hooks'
import { isCustomOpen, usePreview } from '../components/preview'
import { OriginalPapers, QuestionCard, sourceLine } from '../components/QuestionCard'
import { Badge, Button, Card, Empty, Field, inputClass, Notice, PageTitle, Segmented, Spinner } from '../components/ui'
import { useScope } from '../context/AppContext'

type Tab = 'search' | 'papers' | 'trends'

const GROUPS = [
  ['repeated', 'Repeated', 'Essentially the same question, with minor wording changes.'],
  ['similar', 'Similar', 'Different wording or numbers, testing the same concept.'],
  ['related', 'Related', 'On the same or a connected topic, closest first.'],
] as const

const SHOWN_AT_A_TIME = 10

function paperTitle(paper: Pick<Paper, 'year' | 'exam_type' | 'session'>): string {
  const kind = paper.exam_type === 'model' ? 'Official model paper' : paper.exam_type === 'annual' ? 'Annual examination' : 'Examination paper'
  return `${paper.year} ${kind}${paper.session ? ` (${paper.session.replace(/-/g, ' ')})` : ''}`
}

function Groups({ groups }: { groups: GroupedQuestions }) {
  const [limit, setLimit] = useState(SHOWN_AT_A_TIME)
  const total = GROUPS.reduce((s, [key]) => s + (groups[key]?.length ?? 0), 0)
  if (!total) return <Empty>No matching questions were found. Check the class and subject, or try the name of the topic.</Empty>
  let room = limit // the closest matches fill the page first
  return (
    <div className="space-y-5">
      {GROUPS.map(([key, title, help]) => {
        const items = groups[key] ?? []
        const visible = items.slice(0, room)
        room -= visible.length
        if (!visible.length) return null
        return (
          <section key={key}>
            <h2 className="font-semibold">{title} <span className="text-slate-500">({items.length})</span></h2>
            <p className="mb-2 text-sm text-slate-600">{help}</p>
            <div className="space-y-2">{visible.map((q) => <ResultCard key={q.id} question={q} />)}</div>
          </section>
        )
      })}
      {total > limit && (
        <Button variant="secondary" onClick={() => setLimit(limit + SHOWN_AT_A_TIME)}>
          Show more ({total - limit} left)
        </Button>
      )}
    </div>
  )
}

function ResultCard({ question }: { question: Question }) {
  const [related, setRelated] = useState<GroupedQuestions | null>(null)
  const [error, setError] = useState('')
  async function toggle() {
    if (related) return setRelated(null)
    try {
      setRelated(await api.related(question.id))
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const all = related ? [...related.repeated.map((q) => ['Repeated', q] as const), ...related.similar.map((q) => ['Similar', q] as const), ...related.related.map((q) => ['Related', q] as const)] : []
  return (
    <QuestionCard question={question}>
      <button type="button" className="text-sm font-medium text-brand-800 underline" onClick={() => void toggle()}>
        {related ? 'Hide other appearances' : 'Find repeats and related'}
      </button>
      {error && <span className="text-sm text-red-700">{error}</span>}
      {related && (
        <ul className="w-full space-y-1 border-t border-slate-200 pt-2 text-sm">
          {all.length === 0 && <li className="text-slate-600">No other versions found.</li>}
          {all.map(([kind, q]) => (
            <li key={q.id}><Badge tone={kind === 'Repeated' ? 'brand' : 'neutral'}>{kind}</Badge> {q.text} <span className="text-slate-500">— {q.source_label}, {sourceLine(q)}</span></li>
          ))}
        </ul>
      )}
    </QuestionCard>
  )
}

function Search() {
  const { scope, chapters } = useScope()
  const [params] = useSearchParams()
  const [text, setText] = useState(params.get('q') ?? '')
  const [chapter, setChapter] = useState<number | null>(null)
  const [includeModel, setIncludeModel] = useState(true)
  const [results, setResults] = useState<GroupedQuestions | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // Arriving from an answer in Ask AI runs the search straight away.
  useEffect(() => {
    if (params.get('q')) void search()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function search(event?: React.FormEvent) {
    event?.preventDefault()
    if (text.trim().length < 3) return setError('Type at least three characters.')
    setBusy(true)
    setError('')
    try {
      setResults(await api.searchQuestions({ ...scope, q: text.trim(), chapter, include_model: includeModel }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <form onSubmit={search} className="space-y-3">
          <Field label="Search past-paper questions">
            <input className={inputClass} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} placeholder="A question, topic or keyword, e.g. molarity" />
          </Field>
          <div className="flex flex-wrap items-center gap-3">
            <select aria-label="Chapter" className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm" value={chapter ?? ''} onChange={(e) => setChapter(e.target.value ? Number(e.target.value) : null)}>
              <option value="">All chapters</option>
              {chapters.map((c) => <option key={c.number} value={c.number}>{c.number}. {c.title}</option>)}
            </select>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={includeModel} onChange={(e) => setIncludeModel(e.target.checked)} />Include official model papers</label>
            <Button type="submit" disabled={busy}>Search</Button>
          </div>
        </form>
      </Card>
      {error && <Notice tone="error">{error}</Notice>}
      {busy ? <Spinner label="Searching…" /> : results && <Groups groups={results} />}
    </div>
  )
}

function Papers() {
  const { scope } = useScope()
  const { data, error, loading } = useLoad(() => api.papers(scope), [scope.class_level, scope.subject])
  const { target, open: openPanel, close } = usePreview()
  const [problem, setProblem] = useState('')

  // The questions open in the side panel, so the other papers stay where they are.
  async function show(paper: Paper) {
    const key = `paper-${paper.id}`
    if (isCustomOpen(target, key)) return close()
    setProblem('')
    try {
      const questions = await api.paperQuestions(scope, paper.id)
      openPanel({ kind: 'custom', key, title: `${paperTitle(paper)}: questions`, content: questions.map((q) => <QuestionCard key={q.id} question={q} />) })
    } catch (e) {
      setProblem((e as Error).message)
    }
  }

  if (loading) return <Spinner />
  if (error) return <Notice tone="error">{error}</Notice>
  if (!data?.length) return <Empty>No papers have been imported for this class.</Empty>
  return (
    <div className="space-y-3">
      {problem && <Notice tone="error">{problem}</Notice>}
      {data.map((paper) => (
        <Card key={paper.id}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-semibold">{paperTitle(paper)}</h2>
              <p className="text-sm text-slate-600">
                {paper.board}{paper.paper_code ? ` · ${paper.paper_code}` : ''}
                {paper.exam_type === 'unspecified' && ' · annual or supplementary not stated by the source'}
              </p>
            </div>
            <Button variant="secondary" aria-expanded={isCustomOpen(target, `paper-${paper.id}`)} onClick={() => void show(paper)}>{isCustomOpen(target, `paper-${paper.id}`) ? 'Hide questions' : 'Show questions'}</Button>
          </div>
          <ul className="mt-2 space-y-1 text-sm">
            {paper.documents.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-2">
                {d.available ? (
                  <DocumentButton id={d.id} label={d.title} prefix=":" />
                ) : <span>{d.title} (file not on this computer)</span>}
                <Badge tone={d.provenance === 'official' ? 'good' : 'warn'}>{d.provenance === 'official' ? 'Official source' : 'Third-party copy'}</Badge>
              </li>
            ))}
          </ul>
          {paper.note && <p className="mt-2 text-sm text-amber-800">{paper.note}</p>}
        </Card>
      ))}
    </div>
  )
}

function Trends() {
  const { scope } = useScope()
  const [includeModel, setIncludeModel] = useState(false)
  const [measure, setMeasure] = useState<'marks' | 'questions'>('marks')
  const { data, error, loading } = useLoad(() => api.analytics(scope, includeModel), [scope.class_level, scope.subject, includeModel])
  if (loading) return <Spinner label="Counting…" />
  if (error) return <Notice tone="error">{error}</Notice>
  if (!data || !data.total_questions) return <Empty>No papers have been imported for this class.</Empty>
  const years = [...new Set(data.papers.map((p) => p.year))]
  return (
    <div className="space-y-4">
      <Notice tone="warn">{data.disclaimer}</Notice>
      <p className="text-sm text-slate-600">{data.total_questions} questions from {data.papers.length} papers ({years.join(', ')}).</p>
      <div className="flex flex-wrap items-center gap-4">
        <Segmented label="Measure" value={measure} onChange={setMeasure} options={[{ value: 'marks', label: 'Marks' }, { value: 'questions', label: 'Questions' }]} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={includeModel} onChange={(e) => setIncludeModel(e.target.checked)} />Include model papers</label>
      </div>
      <Card>
        <BarChart title={measure === 'marks' ? 'Marks by chapter' : 'Questions by chapter'} unit={measure}
          bars={[...data.chapters].sort((a, b) => b[measure] - a[measure]).map((c) => ({
            key: String(c.chapter), label: `${c.chapter}. ${c.title}`, value: c[measure],
            detail: Object.entries(c.by_year).map(([y, v]) => `${y}: ${v[measure]}`).join(', ') + (measure === 'marks' && c.unknown_marks ? ` (${c.unknown_marks} parts without printed marks)` : ''),
          }))} />
        <p className="mt-2 text-xs text-slate-500">{data.marks_note}</p>
      </Card>
      <Card>
        <h2 className="font-semibold">Most frequently tested topics</h2>
        <p className="mb-2 text-xs text-slate-500">{data.topics_note}</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b border-slate-300"><th className="py-1">Topic</th><th>Ch</th><th className="text-right">Questions</th><th className="text-right">Marks</th><th className="pl-3">Years</th></tr></thead>
            <tbody>
              {data.topics.slice(0, 15).map((t) => (
                <tr key={t.topic_id} className="border-b border-slate-100"><td className="py-1">{t.title}</td><td>{t.chapter}</td><td className="text-right tabular-nums">{t.questions}</td><td className="text-right tabular-nums">{t.marks}</td><td className="pl-3 text-slate-600">{t.years.join(', ')}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <section>
        <h2 className="mb-2 font-semibold">Questions that appeared more than once</h2>
        {data.repeated.length === 0 ? <Empty>No repeated questions were detected.</Empty> : (
          <div className="space-y-2">
            {data.repeated.map((r, i) => (
              <Card key={i}>
                <div className="mb-1 flex flex-wrap gap-2"><Badge tone="brand">Appeared {r.times} times</Badge><Badge>{r.years.join(', ')}</Badge></div>
                <p className="font-medium">{r.text}</p>
                <details className="mt-1 text-sm"><summary className="cursor-pointer">Show each appearance</summary>
                  <ul className="mt-1 list-disc pl-5">{r.occurrences.map((q) => <li key={q.id}>{q.source_label}, {sourceLine(q)}: {q.text}
                    <span className="ml-2 inline-flex flex-wrap gap-3 align-middle"><OriginalPapers question={q} /></span></li>)}</ul>
                </details>
              </Card>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

export function PastPapers() {
  const { scope } = useScope()
  const [tab, setTab] = useState<Tab>('search')
  return (
    <div className="space-y-4">
      <PageTitle title="Past Papers" subtitle="Find questions, open original papers and see historical trends." />
      <Segmented label="View" value={tab} onChange={setTab} options={[{ value: 'search', label: 'Search' }, { value: 'papers', label: 'Papers' }, { value: 'trends', label: 'Trends' }]} />
      {/* Changing class or subject starts the view afresh. */}
      <div key={`${scope.class_level}-${scope.subject}`}>{tab === 'search' ? <Search /> : tab === 'papers' ? <Papers /> : <Trends />}</div>
    </div>
  )
}
