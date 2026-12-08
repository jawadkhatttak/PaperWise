import { useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Question, QuestionType, SourceType } from '../api/types'
import { useStore } from '../components/hooks'
import { PracticeRunner } from '../components/PracticeRunner'
import { Button, Card, Field, inputClass, Notice, PageTitle, Segmented, Spinner } from '../components/ui'
import { useApp, useScope } from '../context/AppContext'
import { newId, put } from '../storage/db'
import { weakChapters } from '../storage/progress'

type Mode = 'chapter' | 'topic' | 'past_paper' | 'weak' | 'random'

const MODES: { value: Mode; label: string }[] = [
  { value: 'chapter', label: 'Chapter-wise' }, { value: 'topic', label: 'Topic-wise' }, { value: 'past_paper', label: 'Past papers' },
  { value: 'weak', label: 'Weak topics' }, { value: 'random', label: 'Random' },
]
// Sources chosen in one mode must not silently empty another.
const TYPES: [QuestionType, string][] = [['mcq', 'Multiple choice'], ['short', 'Short'], ['long', 'Long']]
const SOURCES: [SourceType, string][] = [['past_paper', 'Past papers'], ['model_paper', 'Model papers'], ['textbook_exercise', 'Textbook exercises'], ['ai_generated', 'AI-generated']]

const toggle = <T,>(list: T[], value: T) => (list.includes(value) ? list.filter((v) => v !== value) : [...list, value])

function Checks<T extends string | number>({ legend, options, selected, onChange }: { legend: string; options: [T, string][]; selected: T[]; onChange: (v: T[]) => void }) {
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium text-slate-700">{legend}</legend>
      <div className="grid gap-1 sm:grid-cols-2">
        {options.map(([value, label]) => (
          <label key={value} className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={selected.includes(value)} onChange={() => onChange(toggle(selected, value))} />{label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function Setup({ onStart }: { onStart: (questions: Question[], mode: Mode) => void }) {
  const { meta, prefs } = useApp()
  const { scope, chapters } = useScope()
  const { records: attempts } = useStore('attempts')
  const [params] = useSearchParams()
  const [mode, setMode] = useState<Mode>(params.get('mode') === 'weak' ? 'weak' : 'chapter')
  const [chosen, setChosen] = useState<number[]>(params.get('chapter') ? [Number(params.get('chapter'))] : [])
  const [topics, setTopics] = useState<number[]>([])
  const [topicChapter, setTopicChapter] = useState<number>(chapters[0]?.number ?? 0)
  const [years, setYears] = useState<number[]>([])
  const [types, setTypes] = useState<QuestionType[]>([])
  const [sources, setSources] = useState<SourceType[]>([])
  const [count, setCount] = useState(10)
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const weak = weakChapters(attempts, prefs.classLevel, prefs.subject)
  const paperYears = meta?.paper_years
    .filter((y) => y.class_level === prefs.classLevel && y.subject === prefs.subject).map((y) => y.year) ?? []
  const topicList = chapters.find((c) => c.number === topicChapter)?.topics ?? []

  async function start() {
    setError('')
    setMessage('')
    setBusy('Choosing questions…')
    try {
      const response = await api.practice({
        ...scope, mode, count,
        chapters: mode === 'weak' ? weak.map((w) => w.chapter) : mode === 'chapter' || mode === 'past_paper' ? chosen : [],
        topics: mode === 'topic' ? topics : [],
        years: mode === 'past_paper' ? years : [],
        types, sources,
        exclude_ids: [],
        include_unchecked: false,
      })
      if (!response.questions.length) return setMessage('No questions match these choices. Try more chapters or sources.')
      if (mode === 'weak') {
        void put('history', { uid: newId(), at: Date.now(), kind: 'revise', classLevel: prefs.classLevel, subject: prefs.subject, text: 'Weak-topic practice', detail: weak.map((w) => w.title).join(', ') })
      }
      onStart(response.questions, mode)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy('')
    }
  }

  async function generate() {
    const chapter = mode === 'topic' ? topicChapter : chosen[0]
    if (!chapter) return setError('Choose one chapter first.')
    setError('')
    setMessage('')
    setBusy('Writing new questions from your textbook…')
    try {
      const response = await api.generate({ ...scope, chapter, type: types[0] ?? 'mcq', count: Math.min(count, 5), topic_id: mode === 'topic' ? topics[0] ?? null : null })
      if (!response.questions.length) return setMessage('No generated question passed the textbook check. Try again.')
      onStart(response.questions, mode)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy('')
    }
  }

  return (
    <Card className="space-y-4">
      <Segmented label="Practice mode" value={mode} options={MODES} onChange={(m) => { setMode(m); setSources([]); setMessage(''); setError('') }} />

      {(mode === 'chapter' || mode === 'past_paper') && (
        <Checks legend={mode === 'chapter' ? 'Chapters' : 'Chapters (optional)'} selected={chosen} onChange={setChosen}
          options={chapters.map((c) => [c.number, `${c.number}. ${c.title}`])} />
      )}
      {mode === 'past_paper' && <Checks legend="Years (optional)" selected={years} onChange={setYears} options={paperYears.map((y) => [y, String(y)])} />}
      {mode === 'topic' && (
        <div className="space-y-3">
          <Field label="Chapter">
            <select className={inputClass} value={topicChapter} onChange={(e) => { setTopicChapter(Number(e.target.value)); setTopics([]) }}>
              {chapters.map((c) => <option key={c.number} value={c.number}>{c.number}. {c.title}</option>)}
            </select>
          </Field>
          <Checks legend="Topics" selected={topics} onChange={setTopics} options={topicList.map((t) => [t.id, `${t.code} ${t.title}`])} />
          <p className="text-xs text-slate-500">Questions are matched to topics automatically, so some topics have few or none.</p>
        </div>
      )}
      {mode === 'weak' && (
        weak.length ? (
          <ul className="list-disc pl-5 text-sm">{weak.map((w) => <li key={w.chapter}>{w.title}: {Math.round(w.accuracy * 100)}% of marks</li>)}</ul>
        ) : <Notice>No weak chapters yet. A chapter appears here after 3 or more answers earning under 60%.</Notice>
      )}

      <Checks legend="Question types (all if none chosen)" selected={types} onChange={setTypes} options={TYPES} />
      <label className="flex items-center gap-2 text-sm">Number of questions
        <select className="rounded-lg border border-slate-300 bg-white px-2 py-1" value={count} onChange={(e) => setCount(Number(e.target.value))}>
          {[5, 10, 15, 20, 30].map((n) => <option key={n}>{n}</option>)}
        </select>
      </label>
      <details>
        <summary className="text-sm font-medium text-brand-800">More options</summary>
        <div className="mt-3 space-y-3">
          <Checks legend={mode === 'past_paper' ? 'Question sources (actual past papers if none chosen)' : 'Question sources (all if none chosen)'} selected={sources} onChange={setSources}
            options={mode === 'past_paper' ? SOURCES.slice(0, 2) : SOURCES} />
        </div>
      </details>

      {error && <Notice tone="error">{error}</Notice>}
      {message && <Notice tone="warn">{message}</Notice>}
      {busy ? <Spinner label={busy} /> : (
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => void start()}>Start practice</Button>
          {(mode === 'chapter' || mode === 'topic') && (
            <Button variant="secondary" onClick={() => void generate()} disabled={!meta?.ai.configured}
              title={meta?.ai.configured ? 'Creates questions from the textbook and labels them as AI-generated' : 'Add an AI provider key to use this'}>
              Generate new AI questions
            </Button>
          )}
        </div>
      )}
    </Card>
  )
}

export function Practice() {
  const { scope } = useScope()
  const location = useLocation()
  // Saved questions and revision lists can start a session directly.
  const preset = (location.state as { questions?: Question[] } | null)?.questions
  const [session, setSession] = useState<{ questions: Question[]; mode: string; scope: string } | null>(
    preset?.length ? { questions: preset, mode: 'revision', scope: '' } : null,
  )
  const key = `${scope.class_level}-${scope.subject}`
  const active = session && (session.scope === '' || session.scope === key) ? session : null
  return (
    <div className="space-y-4">
      <PageTitle title="Practice" subtitle="Every question shows where it comes from." />
      {active && <PracticeRunner questions={active.questions} mode={active.mode} onFinish={() => setSession(null)} />}
      {/* Hidden rather than removed, so the student's choices are still there afterwards. */}
      <div hidden={!!active}><Setup key={key} onStart={(questions, mode) => setSession({ questions, mode, scope: key })} /></div>
    </div>
  )
}
