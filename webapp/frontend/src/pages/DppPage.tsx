import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { getDpp, listDppEvents, type DppEvent, type DppRecord } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { DppView } from '../features/dpp/DppView'
import { dppLoadError } from '../features/dpp/loadError'
import { RecyclePanel } from '../features/dpp/RecyclePanel'
import { StatusPanel } from '../features/dpp/StatusPanel'

// Each result remembers which id it is for, so a new id shows "loading" instead of the old passport.
type State =
  | { kind: 'error'; id: string; message: string }
  | { kind: 'ready'; id: string; dpp: DppRecord; events: DppEvent[] | null }

/** Public page of a product passport: where the ML flow (and later the QR resolver) lands. */
export function DppPage() {
  const { dppId = '' } = useParams()
  const { user } = useAuth()
  const [result, setResult] = useState<State | null>(null)
  // Bumped after a status change: reloads the passport and its journey in place.
  const [reload, setReload] = useState(0)
  const state = result?.id === dppId ? result : null

  useEffect(() => {
    let live = true
    // Both requests start together; the journey is optional, so its failure only hides it.
    const events = listDppEvents(dppId).catch(() => null)
    getDpp(dppId)
      .then(async (dpp) => {
        const ev = await events
        if (live) setResult({ kind: 'ready', id: dppId, dpp, events: ev })
      })
      .catch((err: unknown) => {
        if (live) setResult({ kind: 'error', id: dppId, message: dppLoadError(err) })
      })
    return () => {
      live = false
    }
  }, [dppId, reload])

  if (!state) return <p className="py-12 text-center text-slate-500">Loading passport…</p>
  if (state.kind === 'error') {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
        <p className="font-semibold text-slate-900">{state.message}</p>
        <p className="mt-1 text-sm text-slate-500">Check the code on the product and try again.</p>
      </div>
    )
  }
  return (
    <DppView dpp={state.dpp} events={state.events} action={
      <div className="space-y-4">
        <StatusPanel dpp={state.dpp} user={user} onChanged={() => setReload((n) => n + 1)} />
        <RecyclePanel dpp={state.dpp} user={user} />
      </div>
    } />
  )
}
