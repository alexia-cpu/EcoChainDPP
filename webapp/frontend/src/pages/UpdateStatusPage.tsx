import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { addDppEvent, type DppEvent } from '../api/endpoints'
import { UploadIcon } from '../components/icons'
import { DppList } from '../features/dpp/DppList'
import { eventError, type EventFailure } from '../features/dpp/eventError'
import { statusLabel } from '../lib/dpp'
import { dteDppId } from '../lib/dte'
import { credentialAccept } from '../lib/fileAccept'

/**
 * Supply-chain companies (manufacturer, logistics, retailer) change a package's status by uploading
 * the signed event (DTE, a vc+jwt). The package comes from the DTE itself; PT2 checks the rest.
 */
export function UpdateStatusPage() {
  const [jwt, setJwt] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<EventFailure | null>(null)
  const [done, setDone] = useState<DppEvent | null>(null)
  const [reload, setReload] = useState(0)

  async function onFile(file: File | undefined) {
    if (!file) return
    setJwt(await file.text())
    setError(null)
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    // Only the surrounding whitespace goes: PT2 keeps and hashes the JWT byte for byte.
    const token = jwt.trim()
    const dppId = dteDppId(token)
    if (!dppId) {
      setError({ message: "This file isn't a signed event (DTE) for a product: no product id found in it.", details: [] })
      return
    }
    setSending(true)
    setError(null)
    try {
      setDone(await addDppEvent(dppId, token))
      setJwt('')
      setReload((n) => n + 1)
    } catch (err) {
      setError(eventError(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl">Update a package's status</h1>
        <p className="mt-1 text-slate-600">
          Upload the event your entity signed (<code>.vc.jwt</code>): shipped to store, received or sold. The package is taken from the file.
        </p>
      </div>

      {done && (
        <section role="status" className="rounded-2xl border border-brand-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold text-brand-800">Status updated</h2>
          <p className="mt-1 text-sm text-slate-600">
            {statusLabel(done.previousStatus)} → <span className="font-semibold">{statusLabel(done.newStatus)}</span> ·{' '}
            <Link to={`/dpp/${done.dppId}`} className="font-semibold text-brand-700 hover:underline">View passport</Link>
          </p>
        </section>
      )}

      <form onSubmit={onSubmit} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-6 text-sm font-semibold text-slate-600 hover:border-brand-400 hover:text-brand-700">
          <UploadIcon className="h-5 w-5" /> Choose a .jwt file
          <input type="file" accept={credentialAccept} className="sr-only"
            onChange={(e) => { void onFile(e.target.files?.[0]); e.target.value = '' }} />
        </label>
        <div>
          <label htmlFor="dte" className="mb-1 block text-sm font-medium text-slate-700">…or paste the JWT</label>
          <textarea id="dte" value={jwt} onChange={(e) => { setJwt(e.target.value); setError(null) }} rows={6}
            spellCheck={false} placeholder="eyJhbGciOiJFUzI1NksiLCJ0eXAiOiJ2Yytqd3Qi…"
            className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs break-all focus:border-brand-500 focus:ring-2 focus:ring-brand-200 focus:outline-none" />
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <p className="font-semibold">{error.message}</p>
            {error.details.length > 0 && (
              <details className="mt-2 text-xs text-red-700">
                <summary className="cursor-pointer font-medium">Show details</summary>
                <ul className="mt-1 list-disc pl-5">{error.details.map((d) => <li key={d}>{d}</li>)}</ul>
              </details>
            )}
          </div>
        )}

        <button type="submit" disabled={sending || !jwt.trim()}
          className="w-full rounded-xl bg-brand-600 px-4 py-3 font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
          {sending ? 'Uploading…' : 'Upload event'}
        </button>
      </form>

      <DppList title="Packages" empty="There are no packages yet." reload={reload} />
    </div>
  )
}
