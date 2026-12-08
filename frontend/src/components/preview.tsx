/**
 * The page preview. A textbook page or an original paper opens in a panel that is docked beside
 * the content (below it on a phone). The content makes room instead of being covered, so the
 * student can keep reading the chat or the list of sources while the page is open, and the page
 * can be zoomed to read small print.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, documentPageUrl, pageImageUrl } from '../api/client'
import { useLoad } from './hooks'
import { Button, Notice, Spinner } from './ui'

export type PreviewTarget =
  | { kind: 'textbook'; textbookId: number; title: string; first: number; last: number; page: number }
  | { kind: 'document'; id: number; label: string }
  /** Any other content, such as the questions of a paper, with a key to tell which one is open. */
  | { kind: 'custom'; key: string; title: string; content: ReactNode }

interface PreviewState {
  target: PreviewTarget | null
  /** Phone only: the sheet can be made taller. */
  tall: boolean
  setTall: (tall: boolean) => void
  open: (target: PreviewTarget) => void
  close: () => void
}

const Context = createContext<PreviewState | null>(null)

export function PreviewProvider({ children }: { children: ReactNode }) {
  const [target, setTarget] = useState<PreviewTarget | null>(null)
  const [tall, setTall] = useState(false)
  const close = useCallback(() => setTarget(null), [])
  return <Context.Provider value={{ target, tall, setTall, open: setTarget, close }}>{children}</Context.Provider>
}

export function usePreview(): PreviewState {
  const value = useContext(Context)
  if (!value) throw new Error('usePreview must be used inside PreviewProvider')
  return value
}

/** True while this exact textbook page is the one shown. */
export const isTextbookPageOpen = (target: PreviewTarget | null, textbookId: number, page: number) =>
  target?.kind === 'textbook' && target.textbookId === textbookId && target.page === page

export const isCustomOpen = (target: PreviewTarget | null, key: string) => target?.kind === 'custom' && target.key === key

export const isDocumentOpen = (target: PreviewTarget | null, id: number) => target?.kind === 'document' && target.id === id

/**
 * Room that the content leaves for the open panel: space on the right of a wide screen, space
 * underneath on a phone. Written out in full so the style sheet generator can find each class.
 */
export function dockClasses(open: boolean, tall: boolean): string {
  if (!open) return ''
  return `${tall ? 'pb-[90vh]' : 'pb-[55vh]'} md:pb-0 md:pr-[45vw] lg:pr-[420px] xl:pr-[480px]`
}

export const ZOOM_STEPS = [0.5, 0.75, 1, 1.5, 2, 3, 4]

export function nextZoom(zoom: number, direction: 1 | -1): number {
  const index = ZOOM_STEPS.findIndex((s) => s >= zoom - 1e-9)
  const at = index === -1 ? ZOOM_STEPS.length - 1 : index
  return ZOOM_STEPS[Math.max(0, Math.min(ZOOM_STEPS.length - 1, at + direction))]
}

function Pager({ page, first, last, onPage }: { page: number; first: number; last: number; onPage: (page: number) => void }) {
  if (first === last) return null
  return (
    <div className="flex items-center gap-2 text-sm">
      <Button variant="secondary" className="px-3 py-1.5" disabled={page <= first} onClick={() => onPage(page - 1)}>Previous</Button>
      <span className="whitespace-nowrap">Page {page}</span>
      <Button variant="secondary" className="px-3 py-1.5" disabled={page >= last} onClick={() => onPage(page + 1)}>Next</Button>
    </div>
  )
}

function ZoomControls({ zoom, onZoom }: { zoom: number; onZoom: (zoom: number) => void }) {
  const small = 'grid h-8 w-8 place-items-center rounded-lg border border-slate-300 bg-white text-lg font-semibold leading-none hover:bg-slate-100 disabled:opacity-40'
  return (
    <div className="flex items-center gap-1.5" role="group" aria-label="Zoom">
      <button type="button" className={small} aria-label="Zoom out" disabled={zoom <= ZOOM_STEPS[0]} onClick={() => onZoom(nextZoom(zoom, -1))}>−</button>
      <button type="button" className="h-8 min-w-14 rounded-lg border border-slate-300 bg-white px-2 text-xs font-semibold hover:bg-slate-100"
        aria-label="Fit the page to the panel" title="Fit to the panel" onClick={() => onZoom(1)}>{Math.round(zoom * 100)}%</button>
      <button type="button" className={small} aria-label="Zoom in" disabled={zoom >= ZOOM_STEPS[ZOOM_STEPS.length - 1]} onClick={() => onZoom(nextZoom(zoom, 1))}>+</button>
    </div>
  )
}

export interface View { zoom: number; x: number; y: number }
const MIN_ZOOM = ZOOM_STEPS[0]
const MAX_ZOOM = ZOOM_STEPS[ZOOM_STEPS.length - 1]
const clampZoom = (z: number) => Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, z))

/** Keeps the page inside the panel: centred while it is smaller than the panel, never dragged out of reach. */
function clampView(view: View, box: { w: number; h: number }, page: { w: number; h: number }): View {
  const w = page.w * view.zoom
  const h = page.h * view.zoom
  const fit = (pos: number, size: number, room: number) => (size <= room ? (room - size) / 2 : Math.min(0, Math.max(room - size, pos)))
  return { zoom: view.zoom, x: fit(view.x, w, box.w), y: fit(view.y, h, box.h) }
}

/**
 * The page picture, handled like an image viewer: the mouse wheel or a touchpad zooms where the
 * pointer is, pinching zooms on a touch screen, dragging moves the page around, and a double
 * click zooms in or back out. At 100% the whole page fits the panel.
 */
function PageImage({ src, alt, view, onView, onError }: { src: string; alt: string; view: View; onView: (view: View) => void; onError?: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null)
  const pointers = useRef(new Map<number, { x: number; y: number }>())
  const pinch = useRef<number | null>(null)
  const [dragging, setDragging] = useState(false)
  const latest = useRef({ view, onView })
  latest.current = { view, onView }

  // The size of the page at 100%: as large as will fit inside the panel.
  const scale = natural && size.w && size.h ? Math.min((size.w - 16) / natural.w, (size.h - 16) / natural.h) : 0
  const page = { w: natural ? natural.w * scale : 0, h: natural ? natural.h * scale : 0 }
  const pageRef = useRef(page)
  pageRef.current = page

  useEffect(() => {
    const el = box.current
    if (!el) return
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight })
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Zoom keeping the point (px, py), in panel coordinates, still under the pointer.
  const zoomAt = useCallback((next: number, px: number, py: number) => {
    const { view: v, onView: set } = latest.current
    const zoom = clampZoom(next)
    const k = zoom / v.zoom
    set(clampView({ zoom, x: px - (px - v.x) * k, y: py - (py - v.y) * k }, { w: el(box).clientWidth, h: el(box).clientHeight }, pageRef.current))
  }, [])

  useEffect(() => {
    const element = box.current
    if (!element) return
    const onWheel = (event: WheelEvent) => {
      event.preventDefault()
      const rect = element.getBoundingClientRect()
      // Touchpad pinch arrives as a wheel with ctrl held and small steps; a mouse wheel moves in big ones.
      const step = event.deltaMode === 1 ? event.deltaY * 33 : event.deltaY
      const speed = event.ctrlKey ? 0.01 : 0.0025
      zoomAt(latest.current.view.zoom * Math.exp(-step * speed), event.clientX - rect.left, event.clientY - rect.top)
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => element.removeEventListener('wheel', onWheel)
  }, [zoomAt])

  // Re-centre or re-limit the page whenever its size or the panel's changes.
  useEffect(() => {
    if (!natural || !size.w) return
    onView(clampView(view, { w: size.w, h: size.h }, page))
  }, [natural, size.w, size.h, scale, view.zoom]) // eslint-disable-line react-hooks/exhaustive-deps

  const local = (event: { clientX: number; clientY: number }) => {
    const rect = box.current!.getBoundingClientRect()
    return { x: event.clientX - rect.left, y: event.clientY - rect.top }
  }
  const distance = () => {
    const [a, b] = [...pointers.current.values()]
    return Math.hypot(a.x - b.x, a.y - b.y)
  }

  function down(event: React.PointerEvent) {
    box.current!.setPointerCapture(event.pointerId)
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (pointers.current.size === 2) pinch.current = distance()
    setDragging(true)
  }
  function move(event: React.PointerEvent) {
    const before = pointers.current.get(event.pointerId)
    if (!before) return
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (pointers.current.size === 2 && pinch.current) {
      const now = distance()
      const [a, b] = [...pointers.current.values()]
      const centre = local({ clientX: (a.x + b.x) / 2, clientY: (a.y + b.y) / 2 })
      zoomAt(view.zoom * (now / pinch.current), centre.x, centre.y)
      pinch.current = now
    } else if (pointers.current.size === 1) {
      onView(clampView({ ...view, x: view.x + event.clientX - before.x, y: view.y + event.clientY - before.y }, size, page))
    }
  }
  function up(event: React.PointerEvent) {
    pointers.current.delete(event.pointerId)
    pinch.current = null
    if (pointers.current.size === 0) setDragging(false)
  }
  function doubleClick(event: React.MouseEvent) {
    const at = local(event)
    if (view.zoom > 1.05) onView(clampView({ zoom: 1, x: 0, y: 0 }, size, page))
    else zoomAt(2.5, at.x, at.y)
  }

  return (
    <div ref={box} data-testid="page-viewer" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onDoubleClick={doubleClick}
      className={`relative min-h-0 flex-1 touch-none select-none overflow-hidden bg-slate-100 ${dragging ? 'cursor-grabbing' : 'cursor-grab'}`}>
      <img key={src} draggable={false} src={src} alt={alt} onError={onError}
        onLoad={(e) => setNatural({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
        className="absolute left-0 top-0 max-w-none rounded border border-slate-200 bg-white"
        style={{ width: page.w * view.zoom || undefined, height: page.h * view.zoom || undefined, transform: `translate(${view.x}px, ${view.y}px)`, opacity: natural ? 1 : 0 }} />
    </div>
  )
}

const el = (ref: { current: HTMLDivElement | null }) => ref.current as HTMLDivElement

interface BodyProps { view: View; onView: (view: View) => void; onZoom: (zoom: number) => void }

function TextbookPage({ target, onPage, view, onView, onZoom }: BodyProps & { target: Extract<PreviewTarget, { kind: 'textbook' }>; onPage: (page: number) => void }) {
  const [missing, setMissing] = useState<number | null>(null)
  return (
    <>
      <Header title={target.title} detail={target.first === target.last ? `Page ${target.page}` : `Pages ${target.first}–${target.last}`} zoom={view.zoom} onZoom={onZoom}>
        <Pager page={target.page} first={target.first} last={target.last} onPage={onPage} />
      </Header>
      {missing === target.page
        ? <p className="p-3 text-sm text-slate-600">Page {target.page} is not in this scan of the book.</p>
        : <PageImage src={pageImageUrl(target.textbookId, target.page)} alt={`Textbook page ${target.page}`} view={view} onView={onView} onError={() => setMissing(target.page)} />}
    </>
  )
}

function DocumentPages({ id, view, onView, onZoom }: BodyProps & { id: number }) {
  const { data, error, loading } = useLoad(() => api.document(id), [id])
  const [page, setPage] = useState(1)
  useEffect(() => setPage(1), [id])
  if (loading) return <div className="p-4"><Spinner /></div>
  if (!data) return <div className="p-4"><Notice tone="error">{error ?? 'The file could not be opened.'}</Notice></div>
  return (
    <>
      <Header title={data.title} detail={data.pages > 1 ? `Page ${page} of ${data.pages}` : undefined} zoom={view.zoom} onZoom={onZoom}>
        <Pager page={page} first={1} last={data.pages} onPage={setPage} />
      </Header>
      <PageImage src={documentPageUrl(id, page)} alt={`${data.title}, page ${page}`} view={view} onView={onView} />
    </>
  )
}

/** A panel that holds ordinary content, scrolling inside the panel. */
function CustomContent({ title, children }: { title: string; children: ReactNode }) {
  const { close, tall, setTall } = usePreview()
  return (
    <>
      <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-3">
        <h2 className="min-w-0 truncate text-sm font-semibold">{title}</h2>
        <div className="flex shrink-0 items-center gap-1">
          <button type="button" onClick={() => setTall(!tall)} aria-pressed={tall} className="rounded-lg px-2 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 md:hidden">{tall ? 'Shorter' : 'Taller'}</button>
          <button type="button" onClick={close} aria-label="Close the page preview" className="-m-1 rounded-lg p-2 text-slate-600 hover:bg-slate-100">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
      </div>
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">{children}</div>
    </>
  )
}

function Header({ title, detail, zoom, onZoom, children }: { title: string; detail?: string; zoom: number; onZoom: (zoom: number) => void; children?: ReactNode }) {
  const { close, tall, setTall } = usePreview()
  return (
    <div className="space-y-2 border-b border-slate-200 p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold">{title}</h2>
          {detail && <p className="text-xs text-slate-600">{detail}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button type="button" onClick={() => setTall(!tall)} aria-pressed={tall}
            className="rounded-lg px-2 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 md:hidden">
            {tall ? 'Shorter' : 'Taller'}
          </button>
          <button type="button" onClick={close} aria-label="Close the page preview" className="-m-1 rounded-lg p-2 text-slate-600 hover:bg-slate-100">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {children}
        <ZoomControls zoom={zoom} onZoom={onZoom} />
      </div>
    </div>
  )
}

export function PreviewPanel() {
  const { target, tall, open, close } = usePreview()
  const [view, setView] = useState<View>({ zoom: 1, x: 0, y: 0 })
  // The buttons zoom about the middle of the page: the viewer re-limits the position after any change.
  const setZoom = (zoom: number) => setView((v) => (zoom === 1 ? { zoom, x: 0, y: 0 } : { ...v, zoom, x: v.x * (zoom / v.zoom), y: v.y * (zoom / v.zoom) }))
  // A different book or paper starts at "fit"; turning pages keeps the zoom the student chose.
  const source = !target ? '' : target.kind === 'textbook' ? `t${target.textbookId}` : target.kind === 'document' ? `d${target.id}` : `c${target.key}`
  useEffect(() => setView({ zoom: 1, x: 0, y: 0 }), [source])
  useEffect(() => {
    if (!target) return
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && close()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [target, close])
  if (!target) return null
  return (
    <aside role="complementary" aria-label="Page preview"
      className={`fixed inset-x-0 bottom-0 z-40 flex flex-col rounded-t-2xl border-t border-slate-200 bg-white shadow-2xl ${tall ? 'h-[90vh]' : 'h-[55vh]'}
                  md:inset-y-0 md:left-auto md:right-0 md:h-auto md:w-[45vw] md:rounded-none md:border-l md:border-t-0 md:shadow-none lg:w-[420px] xl:w-[480px]`}>
      {target.kind === 'custom' ? <CustomContent title={target.title}>{target.content}</CustomContent>
        : target.kind === 'textbook'
        ? <TextbookPage target={target} onPage={(page) => open({ ...target, page })} view={view} onView={setView} onZoom={setZoom} />
        : <DocumentPages id={target.id} view={view} onView={setView} onZoom={setZoom} />}
    </aside>
  )
}
