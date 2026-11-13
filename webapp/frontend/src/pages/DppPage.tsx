import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { ApiError } from '../api/client'
import { getDpp, listDppEvents, type DppEvent, type DppRecord } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { DppView } from '../features/dpp/DppView'
import { RecyclePanel } from '../features/dpp/RecyclePanel'

type State =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; dpp: DppRecord; events: DppEvent[] | null }

function loadError(err: unknown): string {
  // PT2 answers 422 for an id that isn't a UUID: for a reader that's the same as not found.
  if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return 'No passport with this id.'
  if (err instanceof ApiError) return err.message
  return 'Could not reach the server. Check your connection and try again.'
}

/** Public page of a product passport: where the ML flow (and later the QR resolver) lands. */
export function DppPage() {
  const { dppId = '' } = useParams()
  const { user } = useAuth()
  const [state, setState] = useState<State>({ kind: 'loading' })

  useEffect(() => {
    let live = true
    // Both requests start together; the journey is optional, so its failure only hides it.
    const events = listDppEvents(dppId).catch(() => null)
    getDpp(dppId)
      .then(async (dpp) => {
        const ev = await events
        if (live) setState({ kind: 'ready', dpp, events: ev })
      })
      .catch((err: unknown) => {
        if (live) setState({ kind: 'error', message: loadError(err) })
      })
    return () => {
      live = false
    }
  }, [dppId])

  if (state.kind === 'loading') return <p className="py-12 text-center text-slate-500">Loading passport…</p>
  if (state.kind === 'error') {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
        <p className="font-semibold text-slate-900">{state.message}</p>
        <p className="mt-1 text-sm text-slate-500">Check the code on the product and try again.</p>
      </div>
    )
  }
  return (
    <div className="space-y-4">
      <RecyclePanel dpp={state.dpp} user={user} />
      <DppView dpp={state.dpp} events={state.events} />
    </div>
  )
}
