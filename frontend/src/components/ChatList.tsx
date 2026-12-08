/** The student's earlier Ask AI conversations, newest first, like the list in a chat application. */
import { useStore } from './hooks'
import { remove } from '../storage/db'

const day = (at: number) => new Date(at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
const titleCase = (s: string) => s[0].toUpperCase() + s.slice(1)

export function ChatList({ activeId, onOpen, onNew }: { activeId: string; onOpen: (uid: string) => void; onNew: () => void }) {
  const { records } = useStore('history')
  const chats = records.filter((r) => r.kind === 'ask').sort((a, b) => b.at - a.at)

  async function del(uid: string) {
    if (!window.confirm('Delete this conversation from this browser?')) return
    await remove('history', uid)
    if (uid === activeId) onNew()
  }

  return (
    <div className="flex h-full flex-col gap-2">
      <button type="button" onClick={onNew}
        className="flex min-h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-bold text-brand-800 hover:bg-brand-100">
        <span aria-hidden="true" className="text-base leading-none">+</span> New chat
      </button>
      {chats.length === 0 ? (
        <p className="px-1 text-sm text-slate-600">Your conversations will be listed here, so you can come back to them.</p>
      ) : (
        <ul aria-label="Earlier conversations" className="min-h-0 flex-1 space-y-px overflow-y-auto">
          {chats.map((c) => (
            <li key={c.uid} className={`group flex items-start rounded-lg ${c.uid === activeId ? 'bg-brand-100' : 'hover:bg-slate-100'}`}>
              <button type="button" onClick={() => onOpen(c.uid)} aria-current={c.uid === activeId ? 'true' : undefined}
                className="min-w-0 flex-1 px-2.5 py-1.5 text-left">
                <span className="block truncate text-[13px] font-semibold text-slate-800">{c.text}</span>
                <span className="block truncate text-[11px] text-slate-600">Class {c.classLevel} {titleCase(c.subject)} · {day(c.at)}</span>
              </button>
              <button type="button" onClick={() => void del(c.uid)} aria-label={`Delete the conversation: ${c.text}`}
                className="m-1.5 rounded p-1 text-slate-500 opacity-0 hover:bg-slate-200 hover:text-red-700 focus:opacity-100 group-hover:opacity-100">
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
