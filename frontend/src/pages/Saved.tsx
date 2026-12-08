import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { Question } from '../api/types'
import { useStore } from '../components/hooks'
import { QuestionCard } from '../components/QuestionCard'
import { Button, Card, Empty, Field, inputClass, Notice, PageTitle, Segmented } from '../components/ui'
import { useApp } from '../context/AppContext'
import { newId, put, remove, type Bookmark, type RevisionList } from '../storage/db'
import { toRevisit } from '../storage/progress'

export function Saved() {
  const { prefs, setPrefs } = useApp()
  const navigate = useNavigate()
  const { records: bookmarks, error } = useStore('bookmarks')
  const { records: lists } = useStore('lists')
  const { records: attempts } = useStore('attempts')
  const [view, setView] = useState<'saved' | 'lists' | 'revisit'>('saved')
  const [name, setName] = useState('')
  const [problem, setProblem] = useState('')
  const mine = bookmarks
    .filter((b) => b.question.class_level === prefs.classLevel && b.question.subject === prefs.subject)
    .sort((a, b) => b.addedAt - a.addedAt)
  const revisit = toRevisit(attempts, prefs.classLevel, prefs.subject)

  /** Question ids can differ between computers, so sessions are rebuilt from stable keys. */
  async function practise(keys: string[]) {
    setProblem('')
    try {
      const questions: Question[] = await api.questionsByKeys(keys.slice(0, 200))
      if (!questions.length) return setProblem('These questions are not in this copy of PaperWise.')
      const { class_level: classLevel, subject } = questions[0]
      if (classLevel !== prefs.classLevel || subject !== prefs.subject) setPrefs({ classLevel, subject })
      navigate('/practice', { state: { questions } })
    } catch (e) {
      setProblem((e as Error).message)
    }
  }

  async function createList(event: React.FormEvent) {
    event.preventDefault()
    if (!name.trim()) return
    const now = Date.now()
    await put('lists', { id: newId(), name: name.trim().slice(0, 80), questionKeys: [], createdAt: now, updatedAt: now })
    setName('')
  }

  const textFor = (key: string): Bookmark | undefined => bookmarks.find((b) => b.key === key)

  function drop(list: RevisionList, key: string) {
    void put('lists', { ...list, questionKeys: list.questionKeys.filter((k) => k !== key), updatedAt: Date.now() })
  }

  return (
    <div className="space-y-4">
      <PageTitle title="Saved Questions" subtitle="Bookmarks and your own revision lists." />
      <Segmented label="View" value={view} onChange={setView} options={[
        { value: 'saved', label: `Bookmarks (${mine.length})` }, { value: 'lists', label: `Revision lists (${lists.length})` }, { value: 'revisit', label: `To revisit (${revisit.length})` },
      ]} />
      {(error || problem) && <Notice tone="error">{error || problem}</Notice>}

      {view === 'saved' && (mine.length === 0 ? <Empty>Use “☆ Save” on any question to keep it here.</Empty> : (
        <div className="space-y-2">
          <Button onClick={() => void practise(mine.map((b) => b.key))}>Practise all saved</Button>
          {mine.map((b) => <QuestionCard key={b.key} question={b.question} />)}
        </div>
      ))}

      {view === 'lists' && (
        <div className="space-y-3">
          <Card>
            <form onSubmit={createList} className="flex flex-wrap items-end gap-2">
              <div className="grow"><Field label="New revision list"><input className={inputClass} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} placeholder="e.g. Before the exam" /></Field></div>
              <Button type="submit">Create</Button>
            </form>
          </Card>
          {lists.map((list) => (
            <Card key={list.id}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-semibold">{list.name} <span className="text-slate-500">({list.questionKeys.length})</span></h2>
                <span className="flex gap-2">
                  <Button disabled={!list.questionKeys.length} onClick={() => void practise(list.questionKeys)}>Practise</Button>
                  <Button variant="danger" onClick={() => window.confirm(`Delete the list "${list.name}"?`) && void remove('lists', list.id)}>Delete</Button>
                </span>
              </div>
              <ul className="mt-2 space-y-1 text-sm">{list.questionKeys.map((key) => (
                <li key={key} className="flex justify-between gap-3"><span>{textFor(key)?.question.text ?? key}</span>
                  <button type="button" className="text-red-700 underline" onClick={() => drop(list, key)}>Remove</button></li>
              ))}</ul>
              {!list.questionKeys.length && <p className="mt-1 text-sm text-slate-600">Add questions with “Add to list” on any question.</p>}
            </Card>
          ))}
        </div>
      )}

      {view === 'revisit' && (revisit.length === 0 ? <Empty>Questions you scored under 60% on will appear here.</Empty> : (
        <div className="space-y-2">
          <Button onClick={() => void practise(revisit.map((a) => a.questionKey))}>Practise these again</Button>
          {revisit.map((a) => <Card key={a.questionKey}><p className="font-medium">{a.questionText}</p><p className="text-sm text-slate-600">Last score {a.awarded}/{a.max} · chapter {a.chapter}</p></Card>)}
        </div>
      ))}
    </div>
  )
}
