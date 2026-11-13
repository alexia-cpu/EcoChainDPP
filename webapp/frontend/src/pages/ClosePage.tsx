import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useParams } from 'react-router'
import { createDeposit, getDpp, type Classification, type DppRecord } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { CATEGORY_STYLES } from '../components/CategoryBadge'
import { closeOutcome, type CloseOutcome } from '../features/dpp/closeOutcome'
import { DppHeader } from '../features/dpp/DppView'
import { KeyValueTable } from '../features/dpp/KeyValueTable'
import { WASTE_STREAMS, percent, rows } from '../lib/dpp'

const TONES: Record<CloseOutcome['tone'], string> = {
  ok: 'border-brand-200 bg-brand-50 text-brand-900',
  warn: 'border-amber-200 bg-amber-50 text-amber-900',
  error: 'border-red-200 bg-red-50 text-red-800',
}

/** Recycling point staff mark the item a citizen handed in as recycled (PT2's deposit). */
export function ClosePage() {
  const { dppId = '' } = useParams()
  const { user, loading } = useAuth()
  const location = useLocation()
  // The ML classification comes from /identify. PT2 needs it, so without it (page reloaded or
  // opened directly) the photo has to be taken again.
  const state = location.state as { classification?: Classification; idempotencyKey?: string } | null
  const classification = state?.classification
  // The key is created with the photo (/identify) and kept in the router state, which survives a
  // reload: a retry or a reload never registers a second deposit for the same photo.
  const [idempotencyKey] = useState(() => state?.idempotencyKey ?? crypto.randomUUID())
  const [dpp, setDpp] = useState<DppRecord | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [outcome, setOutcome] = useState<CloseOutcome | null>(null)
  const isPoint = user?.roles.includes('RECYCLING_POINT') ?? false

  useEffect(() => {
    if (!isPoint) return
    getDpp(dppId).then(setDpp, () => setLoadError('No passport with this id.'))
  }, [dppId, isPoint])

  if (loading) return <p className="py-8 text-center text-slate-500">Loading…</p>
  if (!isPoint) return <Navigate to={`/dpp/${encodeURIComponent(dppId)}`} replace />

  async function markRecycled() {
    if (!dpp || !classification || sending) return
    setSending(true)
    setOutcome(null)
    try {
      const deposit = await createDeposit({ productId: dpp.productId, classification }, idempotencyKey)
      setOutcome(closeOutcome(deposit))
      if (deposit.result === 'ACCEPTED') setDpp({ ...dpp, status: 'RECYCLED' })
    } catch (err) {
      setOutcome(closeOutcome(err))
    } finally {
      setSending(false)
    }
  }

  const stream = dpp ? WASTE_STREAMS[dpp.decoded?.credentialSubject?.characteristics?.wasteStream] : undefined
  const recycledNow = outcome?.tone === 'ok'

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-slate-900">Close passport</h1>
        <Link to="/identify" className="shrink-0 text-sm font-medium text-slate-600 hover:underline">Back</Link>
      </div>

      {loadError && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{loadError}</p>}
      {!dpp && !loadError && <p className="py-8 text-center text-slate-500">Loading passport…</p>}

      {dpp && (
        <>
          <DppHeader dpp={dpp} />
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <KeyValueTable rows={rows([
              ['Container', stream?.label],
              ['Detected material', classification && (CATEGORY_STYLES[classification.materialCategory]?.label ?? classification.materialCategory)],
              ['Confidence', classification && percent(classification.confidence)],
              ['Model', classification?.modelVersion],
            ])} />
          </div>

          {outcome && (
            <div role="status" className={`rounded-2xl border p-4 ${TONES[outcome.tone]}`}>
              <p className="font-semibold">{outcome.text}</p>
              {outcome.reasons && outcome.reasons.length > 0 && (
                <ul className="mt-2 list-disc pl-5 text-sm">{outcome.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
              )}
            </div>
          )}

          {dpp.status === 'RECYCLED' && !recycledNow ? (
            <p className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-center font-semibold text-slate-700">Already recycled</p>
          ) : !classification ? (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-amber-900">
              <p className="font-semibold">Take the photo again</p>
              <p className="mt-1 text-sm">The material detected in the photo is needed to register the item.</p>
              <Link to="/identify" className="mt-3 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700">
                Identify the product
              </Link>
            </div>
          ) : !recycledNow && (
            <button type="button" onClick={markRecycled} disabled={sending}
              className="w-full rounded-xl bg-brand-600 px-4 py-3 font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50">
              {sending ? 'Registering…' : 'Mark as recycled'}
            </button>
          )}
          {recycledNow && (
            <Link to="/identify" className="block text-center text-sm font-semibold text-brand-700 hover:underline">Identify another product</Link>
          )}
        </>
      )}
    </div>
  )
}
