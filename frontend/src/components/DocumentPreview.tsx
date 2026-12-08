/** Buttons that open an original paper or other source file in the page preview panel. */
import { isDocumentOpen, usePreview } from './preview'

export function DocumentButton({ id, label, prefix = '' }: { id: number; label: string; prefix?: string }) {
  const { target, open, close } = usePreview()
  const shown = isDocumentOpen(target, id)
  return (
    <button type="button" className="text-left text-sm font-medium text-brand-800 underline" aria-expanded={shown}
      onClick={() => (shown ? close() : open({ kind: 'document', id, label }))}>
      {shown ? 'Close' : 'View'}{prefix} {label}
    </button>
  )
}

/** One button per file. The chosen file opens in the side panel, so nothing moves below the buttons. */
export function DocumentToggles({ documents }: { documents: { id: number; label: string }[] }) {
  return <>{documents.map((d) => <DocumentButton key={d.id} id={d.id} label={d.label} />)}</>
}
