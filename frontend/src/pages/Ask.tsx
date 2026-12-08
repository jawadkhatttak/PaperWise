/** Ask a question, then keep asking follow-ups until it makes sense. */
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { ClassLevel } from '../api/types'
import { AnswerView } from '../components/AnswerView'
import { ChatList } from '../components/ChatList'
import { EXAMPLES } from '../components/examples'
import { Icon } from '../components/icons'
import { PhotoInput } from '../components/PhotoInput'
import { Button, Field, inputClass, Notice, Spinner } from '../components/ui'
import { useApp, useScope } from '../context/AppContext'
import { chatHistory, loadChat, newChat, saveChat, type Chat, type Turn } from '../storage/chat'
import { get, newId, put } from '../storage/db'

const FOLLOW_UPS = [
  'Explain it more simply', 'Explain it step by step', 'Give me an example', 'Make it shorter', "I still don't understand",
]

/** Enter sends; Shift+Enter starts a new line. */
const onEnter = (send: () => void) => (event: React.KeyboardEvent) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
    event.preventDefault()
    send()
  }
}

const scopeKey = (level: number, subject: string) => `${level}-${subject}`

/** The chapter and marks choices: a small button that opens a menu, which closes on a click anywhere else or Escape. */
function OptionsMenu({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const outside = (event: PointerEvent) => !root.current?.contains(event.target as Node) && setOpen(false)
    const escape = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])
  return (
    <div ref={root} className="relative">
      <button type="button" aria-expanded={open} aria-label="Options: chapter and marks" title="Options: chapter and marks" onClick={() => setOpen(!open)}
        className={`grid h-10 w-10 place-items-center rounded-full hover:bg-slate-100 hover:text-brand-800 ${open ? 'bg-brand-100 text-brand-800' : 'text-slate-600'}`}>
        <Icon name="options" />
      </button>
      {open && <div className="absolute bottom-full left-0 z-20 mb-2 w-72 max-w-[80vw] space-y-3 rounded-xl border border-slate-200 bg-white p-3 shadow-lg">{children}</div>}
    </div>
  )
}

export function Ask() {
  const { scope } = useScope()
  const { setPrefs } = useApp()
  const [params, setParams] = useSearchParams()
  const saved = params.get('chat')
  const fresh = params.get('new')
  const [round, setRound] = useState(0)

  // "New chat" from the sidebar: forget the open conversation and start an empty one.
  useEffect(() => {
    if (!fresh) return
    saveChat(scopeKey(scope.class_level, scope.subject), newChat())
    setRound((n) => n + 1)
    setParams({}, { replace: true })
  }, [fresh]) // eslint-disable-line react-hooks/exhaustive-deps

  // Reopen a conversation from the revision history, without asking anything again.
  useEffect(() => {
    if (!saved) return
    let active = true
    const give = (next: Record<string, string>) => active && setParams(next, { replace: true })
    get('history', saved)
      .then((entry) => {
        if (!active) return
        if (!entry) return give({})
        setPrefs({ classLevel: entry.classLevel, subject: entry.subject })
        if (!entry.chat?.length) return give({ q: entry.text }) // saved before answers were kept
        saveChat(scopeKey(entry.classLevel, entry.subject), { id: entry.uid, startedAt: entry.at, turns: entry.chat })
        give({})
      })
      .catch(() => give({}))
    return () => {
      active = false
    }
  }, [saved]) // eslint-disable-line react-hooks/exhaustive-deps

  if (saved) return <Spinner label="Opening the saved answer…" />
  const key = scopeKey(scope.class_level, scope.subject)
  // Each class and subject has its own conversation.
  return <Conversation key={`${key}-${round}`} chatKey={key} />
}

function Conversation({ chatKey }: { chatKey: string }) {
  const { meta, prefs, setPrefs } = useApp()
  const { scope, chapters } = useScope()
  const [params, setParams] = useSearchParams()
  const asked = params.get('q') ?? ''
  const [chat, setChat] = useState<Chat>(() => (asked ? null : loadChat(chatKey)) ?? newChat())
  // One box serves the first question and every follow-up, like a chat application.
  const [draft, setDraft] = useState(asked)
  const [showList, setShowList] = useState(false)
    const box = useRef<HTMLTextAreaElement>(null)
  const [chapter, setChapter] = useState<number | null>(null)
  const [marks, setMarks] = useState<number | null>(null)
  const [error, setError] = useState('')
  const newest = useRef<HTMLLIElement>(null)
  const autoSent = useRef(false)

  const { turns } = chat
  const waiting = turns.some((t) => !t.response && !t.error)
  const subject = meta?.subjects.find((s) => s.code === prefs.subject)?.name ?? ''
  const canChat = !!meta?.ai.configured

  useEffect(() => saveChat(chatKey, chat), [chatKey, chat])
  useEffect(() => {
    const el = box.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`
  }, [draft])
  useEffect(() => {
    if (turns.length > 1) newest.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [turns.length])

  async function send(text: string, earlier: Turn[] = turns) {
    const trimmed = text.trim()
    const history = chatHistory(earlier)
    const first = history.length === 0
    if (!trimmed || (first && trimmed.length < 3)) return setError('Type a question first.')
    if (waiting) return
    setError('')
    setDraft('')
    const turn: Turn = { id: newId(), text: trimmed }
    // A first question starts its own conversation, so it never overwrites a saved one.
    const { id, startedAt } = earlier.length ? chat : newChat()
    setChat({ id, startedAt, turns: [...earlier, turn] })
    if (asked) setParams({}, { replace: true })
    const finish = (changes: Partial<Turn>) =>
      setChat((c) => ({ ...c, turns: c.turns.map((t) => (t.id === turn.id ? { ...t, ...changes } : t)) }))
    try {
      const response = first
        ? await api.ask({ ...scope, question: trimmed, chapter, marks })
        : await api.followUp({ ...scope, messages: [...history, { role: 'user', content: trimmed }] })
      finish({ response })
      // Saved with its answers, so the revision history can show it again.
      const answered = [...earlier.filter((t) => t.response), { ...turn, response }]
      await put('history', {
        uid: id, at: startedAt, kind: 'ask', classLevel: prefs.classLevel, subject: prefs.subject,
        text: answered[0].text, detail: response.status, chat: answered,
      }).catch(() => setError('Your browser would not save this answer to the revision history.'))
    } catch (e) {
      finish({ error: (e as Error).message })
    }
  }

  // "Ask again in Class 10" arrives here and sends the question straight away. The class is
  // part of the request, so it is only sent once the screen has really switched to it.
  useEffect(() => {
    if (Number(params.get('send')) !== scope.class_level || !asked || autoSent.current) return
    autoSent.current = true
    void send(asked, [])
  }, [params, scope.class_level]) // eslint-disable-line react-hooks/exhaustive-deps

  function switchClass(classLevel: ClassLevel, text: string) {
    setParams({ q: text, send: String(classLevel) }, { replace: true })
    setPrefs({ classLevel })
  }

  function startOver() {
    setChat(newChat())
    setDraft('')
    setError('')
    setShowList(false)
  }

  function openChat(uid: string) {
    setShowList(false)
    setParams({ chat: uid })
  }

  const last = turns[turns.length - 1]
  const seen = new Set<string>()
  const empty = turns.length === 0
  const examples = EXAMPLES[`${prefs.subject}-${prefs.classLevel}`] ?? []

  return (
    <div>
      <section className="flex min-h-[calc(100dvh-10rem)] min-w-0 flex-1 flex-col md:min-h-[calc(100dvh-4rem)]">
        <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-2 md:hidden">
          <button type="button" aria-expanded={showList} onClick={() => setShowList(!showList)}
            className="min-h-10 rounded-lg px-2 text-sm font-bold text-brand-800 hover:bg-slate-100">Chats {showList ? '▴' : '▾'}</button>
          <Button variant="secondary" className="px-3 py-1.5" onClick={startOver}>New chat</Button>
        </div>
        {showList && (
          <div className="max-h-72 overflow-y-auto border-b border-slate-200 bg-white p-3 md:hidden">
            <ChatList activeId={chat.id} onOpen={openChat} onNew={startOver} />
          </div>
        )}

        <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 pt-6">
          {empty ? (
            <div className="my-auto space-y-4 py-8 text-center">
              <h1 className="text-3xl font-extrabold tracking-tight">What are you stuck on?</h1>
              <p className="text-slate-600">Ask about Class {prefs.classLevel} {subject}. The answer comes from your textbook, with the page. Then keep asking until it makes sense.</p>
              {examples.length > 0 && (
                <div className="flex flex-wrap justify-center gap-2" aria-label="Example questions">
                  {examples.map((text) => (
                    <button key={text} type="button" onClick={() => void send(text)}
                      className="rounded-full border border-slate-200 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100">{text}</button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <ol aria-label="Conversation" className="space-y-5 pb-4">
              {turns.map((turn, index) => {
                const listedBefore = new Set(seen)
                turn.response?.past_questions.forEach((q) => seen.add(q.key))
                return (
                  <li key={turn.id} ref={turn.id === last.id ? newest : undefined} className="scroll-mt-4 space-y-3">
                    <p className="ml-auto w-fit max-w-[85%] whitespace-pre-line rounded-2xl bg-brand-100 px-4 py-2">
                      <span className="sr-only">You asked: </span>{turn.text}
                    </p>
                    {turn.response ? (
                      <AnswerView response={turn.response} asked={turn.text} first={index === 0} seen={listedBefore}
                        onSwitchClass={(level) => switchClass(level, turn.text)} />
                    ) : turn.error ? (
                      <div className="space-y-2">
                        <Notice tone="error">{turn.error}</Notice>
                        {turn.id === last.id && <Button variant="secondary" onClick={() => void send(turn.text, turns.slice(0, -1))}>Try again</Button>}
                      </div>
                    ) : <Spinner label="Writing the answer…" />}
                  </li>
                )
              })}
            </ol>
          )}
        </div>

        {/* The question box stays at the bottom of the screen, as in any chat application. */}
        <div className="sticky bottom-14 z-10 bg-slate-50 px-4 pb-3 pt-2 md:bottom-0">
          <div className="mx-auto w-full max-w-3xl space-y-2">
            {error && <Notice tone="error">{error}</Notice>}
            {canChat && last?.response?.status === 'answered' && (
              <div className="no-scrollbar flex gap-2 overflow-x-auto">
                {FOLLOW_UPS.map((text) => (
                  <button key={text} type="button" disabled={waiting} onClick={() => void send(text)}
                    className="whitespace-nowrap rounded-full border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-100 disabled:opacity-50">
                    {text}
                  </button>
                ))}
              </div>
            )}
            {!empty && !canChat ? (
              <Notice>Add an AI key to the .env file to ask follow-up questions.</Notice>
            ) : (
              <div className="flex items-end gap-1 rounded-2xl border border-slate-300 bg-white p-1.5 shadow-sm transition focus-within:border-brand-600 focus-within:ring-4 focus-within:ring-brand-600/20">
                <PhotoInput compact onText={setDraft} label="Add a photo of a printed question" />
                {empty && (
                  <OptionsMenu>
                    <Field label="Chapter">
                      <select className={inputClass} value={chapter ?? ''} onChange={(e) => setChapter(e.target.value ? Number(e.target.value) : null)}>
                        <option value="">All chapters</option>
                        {chapters.map((c) => <option key={c.number} value={c.number}>{c.number}. {c.title}</option>)}
                      </select>
                    </Field>
                    <Field label="Marks (sets the answer length)">
                      <select className={inputClass} value={marks ?? ''} onChange={(e) => setMarks(e.target.value ? Number(e.target.value) : null)}>
                        <option value="">Automatic</option>
                        {[1, 2, 3, 4, 7].map((v) => <option key={v} value={v}>{v}</option>)}
                      </select>
                    </Field>
                  </OptionsMenu>
                )}
                <textarea ref={box} aria-label={empty ? 'Your question' : 'Your follow-up question'} rows={1} maxLength={2000} autoFocus
                  className="bare-field block min-h-10 min-w-0 flex-1 resize-none bg-transparent px-2 py-2 text-base outline-none placeholder:text-slate-500"
                  placeholder={empty ? 'Ask a question about your textbook…' : 'Ask a follow-up question…'}
                  value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={onEnter(() => void send(draft))} />
                <button type="button" aria-label="Send" disabled={waiting || !draft.trim()} onClick={() => void send(draft)}
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-brand-700 text-white hover:bg-brand-800 disabled:opacity-40">
                  <Icon name="send" />
                </button>
              </div>
            )}
            <p className="text-center text-xs text-slate-600">AI answers can be wrong. Check them against your textbook page.</p>
          </div>
        </div>
      </section>
    </div>
  )
}
