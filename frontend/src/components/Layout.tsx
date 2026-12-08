import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ChatList } from './ChatList'
import { loadChat } from '../storage/chat'
import { useApp } from '../context/AppContext'
import type { ClassLevel } from '../api/types'
import { Icon, type IconName } from './icons'
import { Logo, LogoMark } from './Logo'
import { dockClasses, PreviewPanel, PreviewProvider, usePreview } from './preview'
import { useTheme } from './theme'
import { Button, Notice, Segmented, Spinner } from './ui'

type NavItem = { to: string; label: string; icon: IconName; tone: string; end?: boolean }

const MAIN: NavItem[] = [
  { to: '/', label: 'Home', icon: 'home', tone: 'var(--color-brand-600)', end: true },
  { to: '/ask', label: 'Ask AI', icon: 'ask', tone: 'var(--tone-ask)' },
]
/** In the middle of the top bar. */
const PRACTISE: NavItem[] = [
  { to: '/practice', label: 'Practice', icon: 'practice', tone: 'var(--tone-practice)' },
  { to: '/papers', label: 'Past papers', icon: 'papers', tone: 'var(--tone-papers)' },
  { to: '/mock', label: 'Mock exams', icon: 'mock', tone: 'var(--tone-mock)' },
]
/** At the bottom left. */
const YOU: NavItem[] = [
  { to: '/progress', label: 'Progress', icon: 'progress', tone: 'var(--tone-progress)' },
  { to: '/saved', label: 'Saved', icon: 'saved', tone: 'var(--tone-saved)' },
]

/** On a phone the first tab is the chat: the home screen and the Ask page both belong to it. */
const TABS: { to: string; label: string; icon: IconName; also?: string }[] = [
  { to: '/', label: 'Ask', icon: 'ask', also: '/ask' },
  { to: '/practice', label: 'Practice', icon: 'practice' },
  { to: '/papers', label: 'Papers', icon: 'papers' },
  { to: '/mock', label: 'Mock', icon: 'mock' },
  { to: '/progress', label: 'Progress', icon: 'progress' },
]

function ThemeButton({ withLabel = false, compact = false }: { withLabel?: boolean; compact?: boolean }) {
  const [theme, toggle] = useTheme()
  const label = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
  return (
    <button type="button" onClick={toggle} aria-label={label} title={label}
      className="flex min-h-10 items-center gap-2 rounded-full border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-100">
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
      {withLabel && <span className={compact ? 'md:hidden xl:inline' : ''}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>}
    </button>
  )
}

/** Class and subject: what the whole app is currently about. */
function ScopePicker({ inline = false }: { inline?: boolean }) {
  const { meta, prefs, setPrefs } = useApp()
  return (
    <div className={inline ? 'flex items-center gap-2' : 'space-y-2'}>
      <Segmented<ClassLevel> nowrap={inline} label="Class" value={prefs.classLevel} onChange={(classLevel) => setPrefs({ classLevel })}
        options={[{ value: 9, label: 'Class 9' }, { value: 10, label: 'Class 10' }]} />
      <select aria-label="Subject" className={`min-w-0 rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm font-medium ${inline ? 'w-36 shrink-0 max-md:w-auto max-md:flex-1' : 'w-full'}`} value={prefs.subject}
        onChange={(e) => setPrefs({ subject: e.target.value })}>
        {(meta?.subjects ?? [{ code: 'chemistry', name: 'Chemistry', is_active: true }]).map((s) => (
          <option key={s.code} value={s.code} disabled={!s.is_active}>{s.name}{s.is_active ? '' : ' (coming later)'}</option>
        ))}
      </select>
    </div>
  )
}

function SideLink({ item, compact }: { item: NavItem; compact: boolean }) {
  return (
    <NavLink to={item.to} end={item.end} title={item.label} className={({ isActive }) =>
      `flex min-h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-semibold ${compact ? 'md:justify-center xl:justify-start' : ''} ${isActive ? 'bg-brand-100 text-brand-800' : 'text-slate-700 hover:bg-slate-100'}`}>
      <span style={{ color: item.tone }}><Icon name={item.icon} className="h-[18px] w-[18px]" /></span>
      <span className={compact ? 'md:hidden xl:inline' : ''}>{item.label}</span>
    </NavLink>
  )
}

/**
 * Left: the logo, Home and Ask AI, the list of earlier chats (as in any chat application) and,
 * at the bottom, Progress and Saved. While a page is open beside the content on a mid-size
 * screen the sidebar shrinks to icons to leave room.
 */
function Sidebar({ compact, hidden }: { compact: boolean; hidden: boolean }) {
  const hide = compact ? 'md:hidden xl:block' : ''
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { prefs } = useApp()
  const active = pathname === '/ask' ? (loadChat(`${prefs.classLevel}-${prefs.subject}`)?.id ?? '') : ''
  return (
    <aside className={`hidden shrink-0 flex-col gap-2.5 overflow-y-auto border-r border-slate-200 bg-white p-3 md:sticky md:top-0 md:h-screen ${hidden ? '' : 'md:flex'} ${compact ? 'md:w-16 md:px-2 xl:w-64 xl:px-3' : 'md:w-64'}`}>
      <NavLink to="/" aria-label="PaperWise home" className="flex justify-center pb-1 xl:justify-start">
        <span className={compact ? 'md:hidden xl:block' : ''}><Logo /></span>
        {compact && <span className="hidden md:block xl:hidden"><LogoMark /></span>}
      </NavLink>
      <nav aria-label="Main">
        <ul>{MAIN.map((l) => <li key={l.to}><SideLink item={l} compact={compact} /></li>)}</ul>
      </nav>
      <div className={`flex min-h-40 flex-1 flex-col border-t border-slate-200 pt-2 ${hide}`}>
        <h2 className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Chats</h2>
        <div className="min-h-0 flex-1">
          <ChatList activeId={active} onOpen={(uid) => navigate(`/ask?chat=${uid}`)} onNew={() => navigate('/ask?new=1')} />
        </div>
      </div>
      <nav aria-label="Your study" className={`border-t border-slate-200 pt-2 ${compact ? 'mt-auto' : ''}`}>
        <ul>{YOU.map((l) => <li key={l.to}><SideLink item={l} compact={compact} /></li>)}</ul>
      </nav>
      <p className={`px-1 text-[11px] leading-snug text-slate-600 ${hide}`}>Your progress stays in this browser. Export a copy from the Progress page now and then.</p>
    </aside>
  )
}

/** The top of the page on a computer: practice sections in the middle, class and subject on the right. */
function TopBar({ hidden, onToggle }: { hidden: boolean; onToggle: () => void }) {
  return (
    <header className="sticky top-0 z-30 hidden h-16 grid-cols-[1fr_auto_1fr] items-center gap-4 border-b border-slate-200 bg-white px-6 md:grid">
      <div className="flex items-center">
        <button type="button" onClick={onToggle} aria-label={hidden ? 'Show the sidebar' : 'Hide the sidebar'} aria-pressed={!hidden} title={hidden ? 'Show the sidebar' : 'Hide the sidebar'}
          className="grid h-10 w-10 place-items-center rounded-lg text-slate-700 hover:bg-slate-100">
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="3" /><path d="M9.5 4.5v15" /></svg>
        </button>
      </div>
      <nav aria-label="Practise" className="flex items-center gap-1 rounded-full bg-slate-100 p-1">
        {PRACTISE.map((l) => (
          <NavLink key={l.to} to={l.to} className={({ isActive }) =>
            `flex min-h-9 items-center gap-2 rounded-full px-3.5 text-sm font-semibold ${isActive ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-700 hover:bg-slate-200 hover:text-slate-900'}`}>
            <span style={{ color: l.tone }}><Icon name={l.icon} className="h-4 w-4" /></span>{l.label}
          </NavLink>
        ))}
      </nav>
      <div className="flex items-center justify-end gap-3">
        <ScopePicker inline />
        <ThemeButton />
      </div>
    </header>
  )
}

function MobileBar() {
  return (
    <header className="border-b border-slate-200 bg-white px-3 py-2 md:hidden">
      <div className="flex items-center justify-between gap-2">
        <NavLink to="/" aria-label="PaperWise home" className="flex items-center gap-2"><LogoMark size={30} /><span className="text-lg font-extrabold tracking-tight text-brand-700">PaperWise</span></NavLink>
        <ThemeButton />
      </div>
      <div className="mt-2"><ScopePicker inline /></div>
    </header>
  )
}

function Tabs() {
  const { pathname } = useLocation()
  return (
    <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-20 flex border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden">
      {TABS.map((t) => {
        const active = t.to === '/' ? pathname === '/' || pathname.startsWith(t.also ?? '/ask') : pathname.startsWith(t.to)
        return (
          <NavLink key={t.to} to={t.to} aria-current={active ? 'page' : undefined}
            className={`flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] font-semibold ${active ? 'text-brand-800' : 'text-slate-600'}`}>
            <Icon name={t.icon} />{t.label}
          </NavLink>
        )
      })}
    </nav>
  )
}

function Shell() {
  const { meta, error, reload } = useApp()
  const { pathname } = useLocation()
  // The chat uses the whole width: its own list on the left, the conversation beside it.
  const wide = pathname === '/ask'
  const { target, tall } = usePreview()
  const [hidden, setHidden] = useState(() => localStorage.getItem('paperwise.sidebar') === 'hidden')
  useEffect(() => { try { localStorage.setItem('paperwise.sidebar', hidden ? 'hidden' : 'shown') } catch { /* blocked storage */ } }, [hidden])
  return (
    <div className="flex min-h-screen">
      <Sidebar compact={!!target} hidden={hidden} />
      {/* The content makes room for the page preview instead of being covered by it. */}
      <div className={`flex min-w-0 flex-1 flex-col ${dockClasses(!!target, tall)}`}>
        <TopBar hidden={hidden} onToggle={() => setHidden(!hidden)} />
        <MobileBar />
        <main className={wide ? 'w-full flex-1' : 'mx-auto w-full max-w-4xl flex-1 px-4 py-6 md:px-8 md:py-8'}>
          {error ? (
            <div className="space-y-3">
              <Notice tone="error">{error}</Notice>
              <Button onClick={reload}>Try again</Button>
            </div>
          ) : meta ? <Outlet /> : <Spinner />}
        </main>
        <footer className={`mx-auto w-full max-w-4xl px-4 pb-24 text-xs text-slate-600 md:px-8 md:pb-6 ${wide ? 'hidden' : ''}`}>
          {meta && <>Curriculum: {meta.curriculum.name}. </>}
          PaperWise is an independent study aid and is not affiliated with BISE Peshawar or the KP Textbook Board.
          Unless marked “Checked”, questions and answers copied from papers and books have not been checked by a teacher.
        </footer>
      </div>
      <Tabs />
      <PreviewPanel />
    </div>
  )
}

export function Layout() {
  return (
    <PreviewProvider>
      <Shell />
    </PreviewProvider>
  )
}
