import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { listDpps, registerDpp, type DppRecord } from '../api/endpoints'
import { UploadIcon } from '../components/icons'
import { registerDppError, type RegisterFailure } from '../features/dpp/registerError'
import { statusLabel } from '../lib/dpp'
import { formatDateTime } from '../lib/format'
import { qrSvg } from '../lib/pointQr'

const svgUrl = (svg: string) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`

/** Manufacturers upload a signed DPP credential (vc+jwt) and get the QR to print on the package. */
export function RegisterDppPage() {
  const [jwt, setJwt] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<RegisterFailure | null>(null)
  const [created, setCreated] = useState<DppRecord | null>(null)
  const [reload, setReload] = useState(0)

  async function onFile(file: File | undefined) {
    if (!file) return
    setJwt(await file.text())
    setError(null)
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSending(true)
    setError(null)
    try {
      // Only the surrounding whitespace goes (a file usually ends in a newline): the JWT itself
      // is sent byte for byte, since PT2 anchors its sha256.
      const dpp = await registerDpp(jwt.trim())
      setCreated(dpp)
      setJwt('')
      setReload((n) => n + 1)
    } catch (err) {
      setError(registerDppError(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="print:hidden">
        <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl">Register a DPP</h1>
        <p className="mt-1 text-slate-600">Upload the product passport credential your entity signed (a <code>vc+jwt</code>).</p>
      </div>

      {created && <CreatedCard dpp={created} onDone={() => setCreated(null)} />}

      <form onSubmit={onSubmit} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm print:hidden">
        <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-6 text-sm font-semibold text-slate-600 hover:border-brand-400 hover:text-brand-700">
          <UploadIcon className="h-5 w-5" /> Choose a .jwt file
          <input type="file" accept=".jwt,.txt,application/vc+jwt,text/plain" className="sr-only"
            onChange={(e) => { void onFile(e.target.files?.[0]); e.target.value = '' }} />
        </label>
        <div>
          <label htmlFor="jwt" className="mb-1 block text-sm font-medium text-slate-700">…or paste the JWT</label>
          <textarea id="jwt" value={jwt} onChange={(e) => { setJwt(e.target.value); setError(null) }} rows={6}
            spellCheck={false} placeholder="eyJhbGciOiJFUzI1NksiLCJ0eXAiOiJ2Yytqd3Qi…"
            className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs break-all focus:border-brand-500 focus:ring-2 focus:ring-brand-200 focus:outline-none" />
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <p className="font-semibold">{error.message}</p>
            {error.details.length > 0 && (
              <ul className="mt-1 list-disc pl-5">{error.details.map((d) => <li key={d}>{d}</li>)}</ul>
            )}
          </div>
        )}

        <button type="submit" disabled={sending || !jwt.trim()}
          className="w-full rounded-xl bg-brand-600 px-4 py-3 font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
          {sending ? 'Registering…' : 'Register DPP'}
        </button>
      </form>

      <MyDpps reload={reload} />
    </div>
  )
}

function CreatedCard({ dpp, onDone }: { dpp: DppRecord; onDone(): void }) {
  const [svg, setSvg] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    qrSvg(dpp.productId).then((s) => live && setSvg(s))
    return () => {
      live = false
    }
  }, [dpp.productId])

  return (
    <section className="rounded-2xl border border-brand-200 bg-white p-6 shadow-sm print:border-0 print:shadow-none">
      <div className="print:hidden">
        <h2 className="text-xl font-bold text-brand-800">DPP registered</h2>
        <p className="mt-1 text-sm text-slate-600">
          Id <span className="font-mono break-all">{dpp.dppId}</span> ·{' '}
          <Link to={`/dpp/${dpp.dppId}`} className="font-semibold text-brand-700 hover:underline">View passport</Link>
        </p>
        <p className="mt-1 text-sm text-slate-500">Print this QR and stick it on the package.</p>
      </div>
      <div className="mt-5 flex flex-col items-center print:mt-0">
        {svg ? (
          <img src={svgUrl(svg)} alt={`QR code of ${dpp.productId}`} className="aspect-square w-full max-w-72 rounded-xl ring-1 ring-slate-200 print:ring-0" />
        ) : (
          <div className="aspect-square w-full max-w-72 animate-pulse rounded-xl bg-slate-100" />
        )}
        <p className="mt-3 font-mono text-xs break-all text-slate-500">{dpp.productId}</p>
      </div>
      <div className="mt-5 flex flex-wrap justify-center gap-3 print:hidden">
        <button onClick={() => window.print()} disabled={!svg}
          className="rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">Print QR</button>
        {svg && (
          <a href={svgUrl(svg)} download={`dpp-${dpp.dppId}.svg`}
            className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Download SVG</a>
        )}
        <button onClick={onDone} className="rounded-xl px-4 py-2 text-sm font-semibold text-slate-500 hover:bg-slate-100">Register another</button>
      </div>
    </section>
  )
}

function MyDpps({ reload }: { reload: number }) {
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
      <h2 className="text-xl font-bold text-slate-900">My DPPs</h2>
      {failed && <p className="mt-3 text-sm text-red-700">Could not load your DPPs.</p>}
      {!failed && items === null && <p className="mt-3 text-sm text-slate-400">Loading…</p>}
      {items?.length === 0 && <p className="mt-3 text-sm text-slate-500">You haven't registered any DPP yet.</p>}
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
