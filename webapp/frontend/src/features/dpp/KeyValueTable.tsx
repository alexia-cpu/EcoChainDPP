import type { ReactNode } from 'react'
import type { Row } from '../../lib/dpp'

/** A two-column table (label | value). Renders nothing when there are no rows. */
export function KeyValueTable({ rows, mono = false }: { rows: Row[]; mono?: boolean }) {
  if (rows.length === 0) return null
  return (
    <table className="w-full text-sm">
      <tbody className="divide-y divide-slate-100">
        {rows.map((r, i) => (
          <tr key={`${r.label}-${i}`} className="align-top">
            <th scope="row" className={`w-2/5 py-2 pr-4 text-left font-medium text-slate-500 ${mono ? 'font-mono text-xs break-all' : ''}`}>
              {r.label}
            </th>
            <td className="py-2 break-words text-slate-900">{r.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** A card with a heading, for one section of the passport. */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-2 text-base font-bold text-slate-900">{title}</h2>
      {children}
    </section>
  )
}
