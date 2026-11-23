import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { listDpps, type DppRecord } from '../../api/endpoints'
import { statusLabel } from '../../lib/dpp'
import { formatDateTime } from '../../lib/format'

/** The DPPs the signed-in entity can see (PT2 decides which), newest first, each linking to its passport. */
export function DppList({ title, empty, reload }: { title: string; empty: string; reload: number }) {
  const [items, setItems] = useState<DppRecord[] | null>(null)
  const [next, setNext] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  const load = useCallback(async (cursor: string | null) => {
    try {
      const page = await listDpps(cursor)
      setItems((prev) => (cursor ? [...(prev ?? []), ...page.items] : page.items))
      setNext(page.nextCursor ?? null)
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])

  useEffect(() => {
    void load(null)
  }, [load, reload])

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm print:hidden">
      <h2 className="text-xl font-bold text-slate-900">{title}</h2>
      {failed && <p className="mt-3 text-sm text-red-700">Could not load the DPPs.</p>}
      {!failed && items === null && <p className="mt-3 text-sm text-slate-400">Loading…</p>}
      {items?.length === 0 && <p className="mt-3 text-sm text-slate-500">{empty}</p>}
      <ul className="mt-3 divide-y divide-slate-100">
        {items?.map((d) => (
          <li key={d.dppId}>
            <Link to={`/dpp/${d.dppId}`} className="flex items-center justify-between gap-3 py-3 hover:bg-slate-50">
              <span className="min-w-0">
                <span className="block truncate font-semibold text-slate-900">{d.decoded?.credentialSubject?.name ?? d.dppId}</span>
                <span className="block text-xs text-slate-500">
                  Batch {d.decoded?.credentialSubject?.batchNumber ?? '—'} · {formatDateTime(d.createdAt)}
                </span>
              </span>
              <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">{statusLabel(d.status)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {next && (
        <button onClick={() => void load(next)} className="mt-3 text-sm font-semibold text-brand-700 hover:underline">Load more</button>
      )}
    </section>
  )
}
