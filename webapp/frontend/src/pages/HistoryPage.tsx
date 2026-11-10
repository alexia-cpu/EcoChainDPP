import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { listMyDeposits, type Deposit } from '../api/endpoints'
import { DepositRow } from '../components/DepositRow'
import { earnedTotals } from '../lib/deposits'
import { formatTokenAmount, TOKEN_SYMBOL } from '../lib/tokens'

export function HistoryPage() {
  const [deposits, setDeposits] = useState<Deposit[] | null>(null)
  const [cursor, setCursor] = useState<string | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState(false)

  useEffect(() => {
    listMyDeposits()
      .then((page) => {
        setDeposits(page.items)
        setCursor(page.nextCursor ?? null)
      })
      .catch(() => setError(true))
  }, [])

  async function loadMore() {
    if (!cursor) return
    setLoadingMore(true)
    try {
      const page = await listMyDeposits(cursor)
      setDeposits((d) => [...(d ?? []), ...page.items])
      setCursor(page.nextCursor ?? null)
    } catch {
      setError(true)
    } finally {
      setLoadingMore(false)
    }
  }

  const accepted = deposits?.filter((d) => d.result === 'ACCEPTED').length ?? 0
  const totals = earnedTotals(deposits ?? [])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">History</h1>
          <p className="text-slate-600">Every item you deposited, with its reward on the blockchain.</p>
        </div>
        <Link to="/scan" className="rounded-lg bg-brand-600 px-4 py-2 font-semibold text-white hover:bg-brand-700">
          Start recycling
        </Link>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:max-w-lg">
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-sm text-slate-500">Items accepted</p>
          <p className="text-2xl font-bold text-slate-900 tabular-nums">
            {deposits ? `${accepted} / ${deposits.length}` : '—'}
          </p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-sm text-slate-500">{TOKEN_SYMBOL} earned</p>
          <p className="text-2xl font-bold text-brand-700 tabular-nums">
            {deposits ? formatTokenAmount(totals.confirmed.toString()) : '—'}
          </p>
          {totals.pending > 0n && (
            <p className="text-xs text-amber-700">+{formatTokenAmount(totals.pending.toString())} pending</p>
          )}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {error && <p className="p-6 text-red-600">Could not load your history.</p>}
        {!error && !deposits && <p className="p-6 text-slate-400">Loading…</p>}
        {deposits?.length === 0 && (
          <p className="p-6 text-slate-500">
            No deposits yet. <Link to="/scan" className="font-semibold text-brand-700 hover:underline">Scan a recycling point</Link> to start.
          </p>
        )}
        <ul className="divide-y divide-slate-100">
          {deposits?.map((d) => <DepositRow key={d.depositId} deposit={d} />)}
        </ul>
        {cursor && (
          <div className="border-t border-slate-100 p-4 text-center">
            <button onClick={loadMore} disabled={loadingMore}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50">
              {loadingMore ? 'Loading…' : 'Load more'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
