import { useState } from 'react'
import { addDppEvent, type DppRecord, type User } from '../../api/endpoints'
import { UploadIcon } from '../../components/icons'
import { statusLabel } from '../../lib/dpp'
import { credentialAccept } from '../../lib/fileAccept'
import { nextStep } from './nextStep'
import { eventError, type EventFailure } from './eventError'

/**
 * "Change status" for the companies in the chain: uploads the event credential (DTE, a vc+jwt
 * signed with tools/dpp_vc.py), like /register-dpp does with the DPP. `onChanged` reloads the page.
 */
export function StatusPanel({ dpp, user, onChanged }: { dpp: DppRecord; user: User | null; onChanged(): void }) {
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<EventFailure | null>(null)
  const step = nextStep(dpp, user)
  if (!step) return null

  async function onFile(file: File | undefined) {
    if (!file) return
    setSending(true)
    setError(null)
    try {
      // Only the surrounding whitespace goes: PT2 keeps and hashes the JWT byte for byte.
      await addDppEvent(dpp.dppId, (await file.text()).trim())
      onChanged()
    } catch (err) {
      setError(eventError(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-base font-bold text-slate-900">Change status</h2>
      <p className="mt-1 text-sm text-slate-600">
        Now <span className="font-semibold">{statusLabel(dpp.status)}</span>. Upload the signed event (<code>.vc.jwt</code>) for this package.
      </p>
      <label className={`mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3 font-semibold text-white shadow-sm hover:bg-brand-700 sm:w-auto ${sending ? 'pointer-events-none opacity-50' : 'cursor-pointer'}`}>
        <UploadIcon className="h-5 w-5" /> {sending ? 'Uploading…' : step.label}
        <input type="file" accept={credentialAccept} className="sr-only" disabled={sending}
          onChange={(e) => { void onFile(e.target.files?.[0]); e.target.value = '' }} />
      </label>
      {error && (
        <div role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <p className="font-semibold">{error.message}</p>
          {error.details.length > 0 && (
            <details className="mt-2 text-xs text-red-700">
              <summary className="cursor-pointer font-medium">Show details</summary>
              <ul className="mt-1 list-disc pl-5">{error.details.map((d) => <li key={d}>{d}</li>)}</ul>
            </details>
          )}
        </div>
      )}
    </div>
  )
}
