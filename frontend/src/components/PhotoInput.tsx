/** Photo → OCR → editable preview → student confirms → the question box is filled. */
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { OcrResult } from '../api/types'
import { Icon } from './icons'
import { Button, inputClass, Notice, Spinner } from './ui'

const TYPES = ['image/jpeg', 'image/png', 'image/webp']
const MAX_BYTES = 8 * 1024 * 1024

/** `compact` is a small camera button for a chat box; its messages open above it. */
export function PhotoInput({ onText, label = 'Add a photo of a printed question', compact = false }: { onText: (text: string) => void; label?: string; compact?: boolean }) {
  const [preview, setPreview] = useState('')
  const [result, setResult] = useState<OcrResult | null>(null)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview])

  function reset() {
    setPreview('')
    setResult(null)
    setError('')
    if (input.current) input.current.value = ''
  }

  async function read(file: File) {
    reset()
    if (!TYPES.includes(file.type)) return setError('Please choose a JPEG, PNG or WebP photo.')
    if (file.size > MAX_BYTES) return setError('The photo is larger than 8 MB.')
    setPreview(URL.createObjectURL(file))
    setBusy(true)
    try {
      const value = await api.ocr(file)
      setResult(value)
      setDraft(value.text)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const trigger = compact
    ? 'grid h-10 w-10 cursor-pointer place-items-center rounded-full text-slate-600 hover:bg-slate-100 hover:text-brand-800 focus-within:ring-2 focus-within:ring-brand-600'
    : 'inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium hover:bg-slate-100 focus-within:ring-2 focus-within:ring-brand-600'
  const panel = compact ? 'absolute bottom-full left-0 z-20 mb-2 w-[min(38rem,90vw)] space-y-2 rounded-xl border border-slate-200 bg-white p-3 shadow-lg' : 'space-y-2'
  return (
    <div className={compact ? 'relative' : 'space-y-2'}>
      <label className={trigger} title={compact ? label : undefined}>
        {compact ? <><Icon name="camera" /><span className="sr-only">{label}</span></> : label}
        <input ref={input} type="file" accept={TYPES.join(',')} className="sr-only" onChange={(e) => e.target.files?.[0] && void read(e.target.files[0])} />
      </label>
      {(error || busy || preview) && <div className={compact ? panel : 'contents'}>
      {error && <Notice tone="error">{error}</Notice>}
      {busy && <Spinner label="Reading the printed text…" />}
      {preview && (
        <div className="grid gap-3 rounded-lg border border-slate-200 p-3 sm:grid-cols-2">
          <img src={preview} alt="Your uploaded question" className="max-h-72 w-full object-contain" />
          {result && (
            <div className="space-y-2">
              {result.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
              <textarea aria-label="Text read from the photo (edit if needed)" className={inputClass} rows={6} value={draft} onChange={(e) => setDraft(e.target.value)} />
              <div className="flex gap-2">
                <Button disabled={!draft.trim()} onClick={() => { onText(draft.trim().slice(0, 2000)); reset() }}>This text is correct</Button>
                <Button variant="secondary" onClick={reset}>Cancel</Button>
              </div>
              <p className="text-xs text-slate-500">Handwriting is not supported yet.</p>
            </div>
          )}
        </div>
      )}
      </div>}
    </div>
  )
}
