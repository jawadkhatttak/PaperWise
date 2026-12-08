import { useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { EXAMPLES } from '../components/examples'
import { Icon, type IconName } from '../components/icons'
import { useStore } from '../components/hooks'
import { PhotoInput } from '../components/PhotoInput'
import { Button, Card, Meter, Notice } from '../components/ui'
import { useApp, useScope } from '../context/AppContext'
import { summary, toRevisit, weakChapters } from '../storage/progress'

const ABOUT =
  'PaperWise helps Class 9 and 10 students prepare for BISE Peshawar exams. Ask a question and get an answer from your ' +
  'textbook, with the page it came from. Practise by chapter, search past papers and take timed mock exams.'

function useHomeData() {
  const { meta, prefs } = useApp()
  const { chapters } = useScope()
  const { records: attempts, error } = useStore('attempts')
  const mine = attempts.filter((a) => a.classLevel === prefs.classLevel && a.subject === prefs.subject)
  const totals = summary(mine)
  const weak = weakChapters(attempts, prefs.classLevel, prefs.subject)
  const revisit = toRevisit(attempts, prefs.classLevel, prefs.subject)
  const subject = meta?.subjects.find((s) => s.code === prefs.subject)?.name ?? ''
  const questionTotal = chapters.reduce((s, c) => s + Object.values(c.question_counts).reduce((a, b) => a + (b ?? 0), 0), 0)
  return { meta, prefs, error, totals, weak, revisit, subject, questionTotal }
}

type Home = ReturnType<typeof useHomeData>

function Notices({ home }: { home: Home }) {
  const { meta, prefs, subject } = home
  return (
    <>
      {home.error && <Notice tone="error">{home.error}</Notice>}
      {meta && !meta.ai.configured && (
        <Notice tone="warn">
          No AI provider is set up, so <strong>Ask AI</strong> shows textbook passages instead of written answers.
          Add a free Gemini, Groq or OpenRouter key to the <code>.env</code> file and restart PaperWise.
        </Notice>
      )}
      {meta && !meta.textbooks.some((t) => t.class_level === prefs.classLevel && t.subject === prefs.subject) && (
        <Notice tone="warn">The Class {prefs.classLevel} {subject} textbook has not been imported yet.</Notice>
      )}
    </>
  )
}

/** A drawing of papers, a tick and a few atoms, for the banner. */
function Doodle() {
  return (
    <svg viewBox="0 0 260 160" aria-hidden="true" className="hidden h-28 w-44 shrink-0 lg:block">
      <rect x="62" y="22" width="92" height="116" rx="12" fill="#fff" opacity=".28" transform="rotate(-10 108 80)" />
      <rect x="88" y="18" width="92" height="116" rx="12" fill="#fff" opacity=".5" transform="rotate(6 134 76)" />
      <rect x="74" y="20" width="92" height="120" rx="12" fill="#fff" />
      <path d="M92 52h52M92 72h34M92 92h44" stroke="#5444d4" strokeWidth="7" strokeLinecap="round" opacity=".85" />
      <path d="M96 118l12 12 26-28" fill="none" stroke="#f59e0b" strokeWidth="10" strokeLinecap="round" strokeLinejoin="round" />
      <g fill="none" stroke="#fff" strokeWidth="4" opacity=".75"><ellipse cx="210" cy="46" rx="30" ry="11" /><ellipse cx="210" cy="46" rx="30" ry="11" transform="rotate(60 210 46)" /><ellipse cx="210" cy="46" rx="30" ry="11" transform="rotate(120 210 46)" /></g>
      <circle cx="210" cy="46" r="7" fill="#fbbf24" />
      <circle cx="30" cy="40" r="8" fill="#fff" opacity=".5" /><circle cx="222" cy="122" r="12" fill="#f472b6" opacity=".9" /><circle cx="40" cy="130" r="6" fill="#fbbf24" />
    </svg>
  )
}

function Tile({ to, icon, tone, title, children }: { to: string; icon: IconName; tone: string; title: string; children: ReactNode }) {
  return (
    <Link to={to} style={{ '--tone': tone } as React.CSSProperties}
      className="group relative flex flex-col gap-2.5 overflow-hidden rounded-2xl border border-slate-200 bg-white p-5 transition hover:-translate-y-0.5 hover:border-[var(--tone)] hover:shadow-lg">
      <span aria-hidden="true" className="absolute -right-8 -top-8 h-24 w-24 rounded-full opacity-15 transition group-hover:opacity-25" style={{ background: 'var(--tone)' }} />
      <span className="grid h-11 w-11 place-items-center rounded-xl text-white" style={{ background: 'var(--tone)' }}><Icon name={icon} className="h-5 w-5" /></span>
      <span className="text-base font-bold">{title}</span>
      <span className="text-sm text-slate-600">{children}</span>
    </Link>
  )
}

function DesktopHome({ home }: { home: Home }) {
  const { meta, prefs, subject, totals, weak, revisit, questionTotal } = home
  return (
    <div className="hidden space-y-5 md:block">
      <div className="flex items-center justify-between gap-6 overflow-hidden rounded-2xl bg-gradient-to-br from-[#7c5cff] via-[#5b4bdb] to-[#2f6bff] px-6 py-5 text-white shadow-md">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Welcome back</h1>
          <p className="text-sm font-semibold opacity-90">Class {prefs.classLevel} {subject}{meta ? ` · ${meta.curriculum.name}` : ''}</p>
          <p className="mt-2 max-w-xl text-sm opacity-95">{ABOUT}</p>
          <div className="mt-3 flex flex-wrap gap-3">
            <Link to="/ask" className="inline-flex min-h-9 items-center rounded-lg bg-[#ffffff] px-4 text-sm font-bold text-[#3f31a8] hover:bg-[#eceaff]">Ask a question</Link>
            <Link to="/practice" className="inline-flex min-h-9 items-center rounded-lg border border-white/60 px-4 text-sm font-bold text-white hover:bg-white/10">Start practising</Link>
          </div>
        </div>
        <Doodle />
      </div>
      <Notices home={home} />

      <section aria-label="Ways to study" className="grid gap-4 md:grid-cols-3">
        <Tile to="/ask" icon="ask" tone="var(--tone-ask)" title="Ask a question">An answer from your textbook, with pages. Ask follow-ups until it is clear.</Tile>
        <Tile to="/papers" icon="papers" tone="var(--tone-papers)" title="Past papers">Search any question and see when it came before. 2021 to 2025.</Tile>
        <Tile to="/mock" icon="mock" tone="var(--tone-mock)" title="Mock exam">65 marks in 180 minutes, in the board's pattern.</Tile>
      </section>

      <section className="grid gap-4 lg:grid-cols-[1.1fr_1fr]">
        <div aria-label="Your numbers" className="grid grid-cols-2 rounded-2xl border border-slate-200 bg-white py-5 sm:grid-cols-4">
          {[
            ['Answered', totals.attempts],
            ['Marks earned', totals.accuracy === null ? '–' : `${Math.round(totals.accuracy * 100)}%`],
            ['To revisit', revisit.length],
            ['Questions available', questionTotal],
          ].map(([label, value], i) => (
            <div key={label as string} className={`px-5 ${i > 0 ? 'sm:border-l sm:border-slate-200' : ''}`}>
              <div className="text-3xl font-extrabold tracking-tight">{value}</div>
              <div className="text-sm text-slate-600">{label}</div>
            </div>
          ))}
        </div>
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-bold">Weak chapters</h2>
            {weak.length > 0 && <Link to="/practice?mode=weak" className="text-sm font-bold text-brand-800 underline">Practise these</Link>}
          </div>
          {weak.length === 0 ? (
            <p className="text-sm text-slate-600">
              {totals.attempts < 3 ? 'Answer a few practice questions and your weak chapters will appear here.' : 'No chapter is below 60% right now.'}
            </p>
          ) : (
            <ul className="space-y-3">
              {weak.slice(0, 4).map((s) => (
                <li key={s.chapter}>
                  <div className="mb-1 flex justify-between text-sm"><span>Ch {s.chapter}: {s.title}</span><span>{Math.round(s.accuracy * 100)}%</span></div>
                  <Meter value={s.accuracy} label={`${s.title} marks earned`} />
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>
    </div>
  )
}

/** On a phone the chat comes first: the question box is the home screen. */
function MobileHome({ home }: { home: Home }) {
  const { prefs } = home
  const navigate = useNavigate()
  const [question, setQuestion] = useState('')
  const [error, setError] = useState('')
  const examples = EXAMPLES[`${prefs.subject}-${prefs.classLevel}`] ?? []

  function ask(text: string) {
    const trimmed = text.trim()
    if (trimmed.length < 3) return setError('Type a question first.')
    navigate(`/ask?q=${encodeURIComponent(trimmed)}&send=${prefs.classLevel}`)
  }

  return (
    <div className="space-y-6 md:hidden">
      <div>
        <h1 className="text-3xl font-extrabold leading-tight tracking-tight">What are you stuck on?</h1>
        <p className="mt-2 text-slate-700">{ABOUT}</p>
      </div>
      <Notices home={home} />
      <div className="rounded-2xl border border-slate-300 bg-white p-4 shadow-sm focus-within:border-brand-600 focus-within:ring-4 focus-within:ring-brand-600/20">
        <textarea aria-label="Your question" rows={3} maxLength={2000} value={question} onChange={(e) => { setQuestion(e.target.value); setError('') }}
          placeholder="Type a question, for example: why does diffusion happen faster in gases?"
          className="bare-field w-full resize-none bg-transparent text-base outline-none placeholder:text-slate-500" />
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="mt-2 flex items-start justify-between gap-3 border-t border-slate-200 pt-3">
          <PhotoInput onText={setQuestion} />
          <Button className="px-5" onClick={() => ask(question)}>Ask</Button>
        </div>
      </div>
      {examples.length > 0 && (
        <div className="flex flex-wrap gap-2" aria-label="Example questions">
          {examples.map((text) => (
            <button key={text} type="button" onClick={() => ask(text)}
              className="rounded-full border border-slate-200 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100">
              {text}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function Dashboard() {
  const home = useHomeData()
  return (
    <>
      <DesktopHome home={home} />
      <MobileHome home={home} />
    </>
  )
}
