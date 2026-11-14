import { useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { createDeposit, getDpp, type Classification, type DppRecord } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { CATEGORY_STYLES } from '../components/CategoryBadge'
import { closeOutcome, type CloseOutcome } from '../features/dpp/closeOutcome'
import { DppHeader } from '../features/dpp/DppView'
import { KeyValueTable } from '../features/dpp/KeyValueTable'
import { percent, rows } from '../lib/dpp'

/** What the point's scanner (/identify) hands over: the item's QR and what the model saw in it. */
export interface RecycleState {
  /** The item's QR text exactly as read: PT2 finds the DPP by it, nothing is parsed. */
  productId: string
  classification: Classification
  /** Created with the scan and kept in the router state, so a retry or reload never registers twice. */
  idempotencyKey: string
}

const TONES: Record<CloseOutcome['tone'], string> = {
  ok: 'border-brand-200 bg-brand-50 text-brand-900',
  warn: 'border-amber-200 bg-amber-50 text-amber-900',
  error: 'border-red-200 bg-red-50 text-red-800',
}

function ScanAgain({ text }: { text: string }) {
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-amber-900">
      <p className="font-semibold">Scan the item again</p>
      <p className="mt-1 text-sm">{text}</p>
      <Link to="/identify" className="mt-3 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700">
        Scan an item
      </Link>
    </div>
  )
}

/**
 * Recycling point staff register the item a citizen hands in: the only POST /recycling/deposits.
 * PT2 compares the DPP with the classification and answers with the DPP's id, shown afterwards.
 */
export function RecyclePage() {
  const { user, loading } = useAuth()
  const state = useLocation().state as Partial<RecycleState> | null
  const ready = state?.productId && state.classification && state.idempotencyKey ? (state as RecycleState) : null
  const [sending, setSending] = useState(false)
  const [outcome, setOutcome] = useState<CloseOutcome | null>(null)
  const [dpp, setDpp] = useState<DppRecord | null>(null)

  if (loading) return <p className="py-8 text-center text-slate-500">Loading…</p>
  if (!user?.roles.includes('RECYCLING_POINT')) return <Navigate to="/" replace />

  async function markRecycled() {
    if (!ready || sending) return
    setSending(true)
    setOutcome(null)
    try {
      const deposit = await createDeposit({ productId: ready.productId, classification: ready.classification }, ready.idempotencyKey)
      setOutcome(closeOutcome(deposit))
      if (deposit.dppId) getDpp(deposit.dppId).then(setDpp, () => {})
    } catch (err) {
      setOutcome(closeOutcome(err))
    } finally {
      setSending(false)
    }
  }

  const c = ready?.classification
  const done = outcome?.tone === 'ok'
  const rejected = outcome?.tone === 'warn'

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-slate-900">Register item</h1>
        <Link to="/identify" className="shrink-0 text-sm font-medium text-slate-600 hover:underline">Back</Link>
      </div>

      {!ready ? (
        <ScanAgain text="The item's QR code and the detected material are needed to register it." />
      ) : (
        <>
          {dpp && <DppHeader dpp={dpp} />}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <KeyValueTable rows={rows([
              ['QR code', ready.productId],
              ['Detected material', c && (CATEGORY_STYLES[c.materialCategory]?.label ?? c.materialCategory)],
              ['Confidence', c && percent(c.confidence)],
              ['Model', c?.modelVersion],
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

          {rejected ? (
            <ScanAgain text="A new scan, with the item and its QR code clearly in view, gets a new check." />
          ) : done ? (
            <Link to="/identify" className="block text-center text-sm font-semibold text-brand-700 hover:underline">Scan another item</Link>
          ) : (
            <button type="button" onClick={markRecycled} disabled={sending}
              className="w-full rounded-xl bg-brand-600 px-4 py-3 font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50">
              {sending ? 'Registering…' : 'Mark as recycled'}
            </button>
          )}
        </>
      )}
    </div>
  )
}
