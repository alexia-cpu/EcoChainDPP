import type { ReactNode } from 'react'
import type { Row } from '../../lib/dpp'

/**
 * A two-column table (label | value). Renders nothing when there are no rows. Long values (DIDs,
 * URLs, hashes) wrap anywhere so they never widen the page. `paths` is for "All data": the label is
 * a JSON path, shown above its value on narrow screens.
 */
export function KeyValueTable({ rows, paths = false }: { rows: Row[]; paths?: boolean }) {
  if (rows.length === 0) return null
  const stack = paths ? 'flex flex-col sm:table-row' : ''
  const cell = paths ? 'sm:table-cell' : ''
  return (
    <table className="w-full table-fixed text-sm">
      <tbody className="divide-y divide-slate-100">
        {rows.map((r, i) => (
          <tr key={`${r.label}-${i}`} className={`align-top ${stack}`}>
            <th scope="row"
              className={`py-2 pr-4 text-left font-medium text-slate-500 [overflow-wrap:anywhere] ${paths ? `pb-0 font-mono text-xs sm:w-2/5 sm:pb-2 ${cell}` : 'w-2/5'}`}>
              {r.label}
            </th>
            <td className={`py-2 text-slate-900 [overflow-wrap:anywhere] ${cell}`}>{r.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** A card with a heading, for one section of the passport. */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-2 text-base font-bold text-slate-900">{title}</h2>
      {children}
    </section>
  )
}
