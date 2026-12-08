/**
 * Horizontal bars for one measure across named categories. One series, so one colour
 * and no legend; every bar is labelled, has a hover/focus tooltip, and a table view.
 */
import { useState } from 'react'

export interface Bar {
  key: string
  label: string
  value: number
  detail: string
}

export function BarChart({ title, unit, bars }: { title: string; unit: string; bars: Bar[] }) {
  const [active, setActive] = useState<string | null>(null)
  const [table, setTable] = useState(false)
  const max = Math.max(...bars.map((b) => b.value), 1)

  return (
    <figure>
      <figcaption className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">{title}</span>
        <button type="button" className="text-sm font-medium text-brand-800 underline" onClick={() => setTable(!table)}>
          {table ? 'Show chart' : 'Show table'}
        </button>
      </figcaption>
      {table ? (
        <table className="w-full text-left text-sm">
          <thead><tr className="border-b border-slate-300"><th className="py-1">Chapter</th><th className="py-1 text-right">{unit}</th><th className="py-1 pl-3">Detail</th></tr></thead>
          <tbody>
            {bars.map((b) => (
              <tr key={b.key} className="border-b border-slate-100">
                <td className="py-1">{b.label}</td><td className="py-1 text-right tabular-nums">{b.value}</td><td className="py-1 pl-3 text-slate-600">{b.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <ul className="space-y-[2px]">
          {bars.map((b) => (
            <li key={b.key} tabIndex={0} aria-label={`${b.label}: ${b.value} ${unit}. ${b.detail}`}
              onMouseEnter={() => setActive(b.key)} onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(b.key)} onBlur={() => setActive(null)}
              className="relative grid grid-cols-1 items-center gap-x-3 rounded px-1 py-1 hover:bg-slate-100 sm:grid-cols-[minmax(0,15rem)_1fr]">
              <span className="truncate text-sm text-slate-700">{b.label}</span>
              <span className="flex items-center gap-2">
                <span className="h-3.5 rounded-r bg-brand-700" style={{ width: `${(b.value / max) * 85}%`, minWidth: b.value ? 3 : 0 }} />
                <span className="text-sm tabular-nums text-slate-700">{b.value}</span>
              </span>
              {active === b.key && (
                <span role="tooltip" className="pointer-events-none absolute right-2 top-full z-10 max-w-xs rounded-md bg-slate-900 px-2 py-1 text-xs text-white shadow">
                  <strong>{b.label}</strong><br />{b.value} {unit}<br />{b.detail}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </figure>
  )
}
