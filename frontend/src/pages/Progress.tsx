import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useStore } from '../components/hooks'
import { Button, Card, Empty, Meter, Notice, PageTitle } from '../components/ui'
import { useApp } from '../context/AppContext'
import { clearAll } from '../storage/db'
import { chapterStats, examSubject, summary, weakTopics } from '../storage/progress'
import { exportProgress, importProgress, MAX_IMPORT_BYTES, parseProgressFile, type ProgressFile } from '../storage/transfer'

function Transfer() {
  const [pending, setPending] = useState<ProgressFile | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  async function download() {
    setError('')
    const blob = new Blob([JSON.stringify(await exportProgress(), null, 1)], { type: 'application/json' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = `paperwise-progress-${new Date().toISOString().slice(0, 10)}.json`
    link.click()
    URL.revokeObjectURL(link.href)
    setMessage('Export downloaded. Keep it somewhere safe.')
  }

  async function choose(file: File) {
    setError('')
    setMessage('')
    try {
      if (file.size > MAX_IMPORT_BYTES) throw new Error('This file is too large to be a PaperWise export.')
      setPending(parseProgressFile(await file.text()))
    } catch (e) {
      setError((e as Error).message)
    }
    if (input.current) input.current.value = ''
  }

  async function apply(mode: 'merge' | 'replace') {
    if (!pending) return
    if (mode === 'replace' && !window.confirm('Replace all progress in this browser with the file? This cannot be undone.')) return
    try {
      const counts = await importProgress(pending, mode)
      setMessage(`Imported ${counts.attempts} answers, ${counts.bookmarks} saved questions, ${counts.lists} lists and ${counts.mocks} mock exams.`)
      setPending(null)
    } catch {
      setError('The browser could not save the imported data.')
    }
  }

  return (
    <Card className="space-y-3">
      <h2 className="font-semibold">Move or back up your progress</h2>
      <Notice tone="warn">Your progress exists only in this browser. Clearing browsing data, using private mode or changing device loses it unless you export it first.</Notice>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => void download()}>Export progress</Button>
        <label className="cursor-pointer rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium hover:bg-slate-100 focus-within:ring-2 focus-within:ring-brand-600">
          Import a file
          <input ref={input} type="file" accept="application/json,.json" className="sr-only" onChange={(e) => e.target.files?.[0] && void choose(e.target.files[0])} />
        </label>
        <Button variant="danger" onClick={() => window.confirm('Delete all progress, saved questions and lists from this browser?') && void clearAll().then(() => setMessage('All progress deleted.'))}>Delete everything</Button>
      </div>
      {pending && (
        <div className="rounded-lg border border-slate-300 p-3 text-sm">
          <p className="mb-2">File exported {pending.exportedAt ? new Date(pending.exportedAt).toLocaleString() : 'at an unknown time'}: {pending.data.attempts.length} answers, {pending.data.bookmarks.length} saved questions.</p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void apply('merge')}>Add to my progress</Button>
            <Button variant="danger" onClick={() => void apply('replace')}>Replace my progress</Button>
            <Button variant="secondary" onClick={() => setPending(null)}>Cancel</Button>
          </div>
        </div>
      )}
      {message && <Notice tone="good">{message}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
    </Card>
  )
}

export function Progress() {
  const { prefs } = useApp()
  const { records: attempts, error } = useStore('attempts')
  const { records: mocks } = useStore('mocks')
  const { records: history } = useStore('history')
  const mine = attempts.filter((a) => a.classLevel === prefs.classLevel && a.subject === prefs.subject)
  const totals = summary(mine)
  const chapters = chapterStats(attempts, prefs.classLevel, prefs.subject)
  const topics = weakTopics(attempts, prefs.classLevel, prefs.subject)
  const results = mocks
    .filter((m) => m.result && m.exam.class_level === prefs.classLevel && examSubject(m.exam) === prefs.subject)
    .sort((a, b) => b.startedAt - a.startedAt)
  const recent = [...mine].sort((a, b) => b.at - a.at).slice(0, 25)
  const events = history.filter((h) => h.classLevel === prefs.classLevel && h.subject === prefs.subject).sort((a, b) => b.at - a.at).slice(0, 30)

  return (
    <div className="space-y-4">
      <PageTitle title="Progress" subtitle={`Class ${prefs.classLevel} ${prefs.subject[0].toUpperCase()}${prefs.subject.slice(1)} results saved in this browser.`} />
      <Link to="/saved" className="-mt-2 inline-block text-sm font-bold text-brand-800 underline md:hidden">Saved questions and revision lists</Link>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[['Answers', totals.attempts], ['Correct', totals.correct], ['Incorrect', totals.incorrect], ['Marks earned', totals.accuracy === null ? '–' : `${Math.round(totals.accuracy * 100)}%`]].map(([label, value]) => (
          <Card key={label as string}><div className="text-2xl font-semibold">{value}</div><div className="text-sm text-slate-600">{label}</div></Card>
        ))}
      </div>
      <p className="text-xs text-slate-500">Correct and incorrect count only multiple choice and numerical answers.</p>

      <Card>
        <h2 className="mb-3 font-semibold">Accuracy by chapter</h2>
        {!chapters.length ? <Empty>No answers yet. <Link className="underline" to="/practice">Start practising</Link>.</Empty> : (
          <ul className="space-y-3">
            {chapters.map((s) => (
              <li key={s.chapter}>
                <div className="mb-1 flex justify-between gap-3 text-sm"><span>{s.chapter}. {s.title}</span><span className="whitespace-nowrap tabular-nums">{Math.round(s.accuracy * 100)}% · {s.attempts} answers</span></div>
                <div className="flex items-center gap-3"><Meter value={s.accuracy} label={`${s.title} marks earned`} />
                  <Link className="text-sm font-medium text-brand-800 underline" to={`/practice?chapter=${s.chapter}`}>Practise</Link></div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {topics.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">Weak topics</h2>
          <ul className="list-disc pl-5 text-sm">{topics.slice(0, 10).map((t) => <li key={t.topic}>{t.topic} (chapter {t.chapter}): {Math.round(t.accuracy * 100)}% over {t.attempts} answers</li>)}</ul>
        </Card>
      )}

      {results.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">Mock exam results</h2>
          <ul className="space-y-1 text-sm">{results.map((r) => <li key={r.id}><Link className="underline" to={`/mock/${r.id}`}>{new Date(r.startedAt).toLocaleDateString()}</Link>: {r.result!.total_awarded} / {r.result!.total_marks} automatically marked</li>)}</ul>
        </Card>
      )}

      {recent.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">Practice history</h2>
          <ul className="divide-y divide-slate-100 text-sm">{recent.map((a) => (
            <li key={a.uid} className="flex justify-between gap-3 py-1.5"><span className="truncate">{a.questionText}</span><span className="whitespace-nowrap tabular-nums text-slate-600">{a.awarded}/{a.max} · {new Date(a.at).toLocaleDateString()}</span></li>
          ))}</ul>
        </Card>
      )}

      {events.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">Revision history</h2>
          <ul className="divide-y divide-slate-100 text-sm">{events.map((h) => (
            <li key={h.uid} className="flex flex-wrap items-baseline justify-between gap-x-3 py-1.5">
              <span>
                {h.kind === 'ask' ? (
                  <>
                    <Link className="font-medium text-brand-800 underline" to={`/ask?chat=${encodeURIComponent(h.uid)}`}>{h.text}</Link>
                    {h.chat && h.chat.length > 1 && <span className="text-slate-500"> · {h.chat.length - 1} follow-up{h.chat.length > 2 ? 's' : ''}</span>}
                    {!h.chat && <span className="text-slate-500"> · answer not saved</span>}
                  </>
                ) : <>{h.text}: {h.detail}</>}
              </span>
              <time className="whitespace-nowrap text-slate-500" dateTime={new Date(h.at).toISOString()}>
                {new Date(h.at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
              </time>
            </li>
          ))}</ul>
        </Card>
      )}
      <Transfer />
    </div>
  )
}
