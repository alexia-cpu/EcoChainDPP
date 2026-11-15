import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../api/client'
import { closeRecyclingSession, getEntity, openRecyclingSession, type Entity, type RecyclingSession } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { ClockIcon, QrIcon } from '../components/icons'
import { useCamera } from '../features/scan/useCamera'
import { formatCountdown, useCountdown } from '../features/scan/useCountdown'
import { useQrScanner } from '../features/scan/useQrScanner'
import { classifyImageData } from '../features/scan/useYoloClassifier'
import { parsePointId } from '../lib/qr'

// Afegim 'capture_item' com a segon pas després de llegir el QR
type Step = 'scanning' | 'capture_item' | 'opening' | 'session' | 'ended'

function openErrorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server. Check your connection and try again.'
  if (err.status === 404) return "That recycling point wasn't found. Check the code and try again."
  return err.message
}

export function ScanPage() {
  const camera = useCamera()
  const { refreshUser } = useAuth()
  const [step, setStep] = useState<Step>('scanning')
  const [scannedQr, setScannedQr] = useState<string | null>(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [session, setSession] = useState<RecyclingSession | null>(null)
  const [point, setPoint] = useState<Entity | null>(null)
  const [endReason, setEndReason] = useState<'closed' | 'expired'>('closed')
  const [error, setError] = useState<string | null>(null)
  const [manualOpen, setManualOpen] = useState(false)
  const [debugScan, setDebugScan] = useState<{
    qr: string
    category: string
    confidence: number
    previewUrl: string
  } | null>(null)

  const opening = useRef(false)
  const { start, stop, status: cameraStatus } = camera

  // La càmera es manté encesa tant per llegir el QR com per fer la foto del producte
  const cameraWanted = step === 'scanning' || step === 'capture_item' || step === 'opening'
  useEffect(() => {
    if (cameraWanted) start()
    else stop()
  }, [cameraWanted, start, stop])

  useEffect(() => {
    if (cameraStatus === 'error') setManualOpen(true)
  }, [cameraStatus])

  const openSession = useCallback(async (pointId: string, qrText?: string) => {
    if (opening.current) return
    opening.current = true
    setError(null)
    setStep('opening')
    try {
      let s: RecyclingSession
      try {
        s = await openRecyclingSession(pointId)
      } catch (err) {
        // A session left open (e.g. the page was reloaded) blocks a new one. PT2 says which
        // one it is: close it and try once more.
        const stale = err instanceof ApiError && err.status === 409 ? err.problem.sessionId : undefined
        if (typeof stale !== 'string') throw err
        await closeRecyclingSession(stale)
        s = await openRecyclingSession(pointId)
      }
      setSession(s)
      setPoint(await getEntity(s.pointId).catch(() => null))
      setStep('session')
    } catch (err) {
      setError(openErrorMessage(err))
      setStep('scanning')
    } finally {
      opening.current = false
    }
  }, [])

  // PAS 1: Només s'activa quan step === 'scanning'. En llegir el QR, passa a 'capture_item'
  useQrScanner(camera, step === 'scanning', (text) => {
    setError(null)
    setScannedQr(text)
    setStep('capture_item')
  })

  // PAS 2: L'usuari allunya la càmera per enquadrar tot el producte i prem el botó
  async function handleCaptureProduct() {
    if (!scannedQr || analyzing) return
    setAnalyzing(true)
    setError(null)

    try {
      const frame = camera.grabFrame()
      if (!frame) {
        setError('No s’ha pogut capturar la imatge. Torna-ho a provar.')
        return
      }

      const classification = await classifyImageData(frame)
      setDebugScan({
        qr: scannedQr,
        category: classification.category,
        confidence: classification.confidence,
        previewUrl: classification.previewUrl,
      })
    } catch (err) {
      setError('Error analitzant la imatge amb el model.')
    } finally {
      setAnalyzing(false)
    }
  }

  function resetToQr() {
    setScannedQr(null)
    setDebugScan(null)
    setError(null)
    setStep('scanning')
  }

  const endSession = useCallback(
    (reason: 'closed' | 'expired') => {
      setEndReason(reason)
      setStep('ended')
      refreshUser().catch(() => {})
    },
    [refreshUser],
  )

  function restart() {
    setSession(null)
    setPoint(null)
    setScannedQr(null)
    setDebugScan(null)
    setError(null)
    setStep('scanning')
  }

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {step === 'session'
              ? 'Recycling session'
              : step === 'capture_item'
                ? 'Pas 2: Enfoca tot el producte'
                : 'Pas 1: Escaneja el codi QR'}
          </h1>
          <p className="text-slate-600">
            {step === 'session'
              ? 'Drop your items into the machine while the session is open.'
              : step === 'capture_item'
                ? 'Allunya una mica el mòbil perquè es vegi l’objecte sencer dins del requadre.'
                : 'Apropa la càmera al codi QR del producte.'}
          </p>
        </div>
        <Link to="/" className="shrink-0 text-sm font-medium text-slate-600 hover:underline">Back</Link>
      </div>

      {(step === 'scanning' || step === 'capture_item' || step === 'opening') && (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="relative aspect-[4/3] bg-slate-900">
            <video ref={camera.videoRef} playsInline muted className="h-full w-full object-cover" />

            {camera.status === 'starting' && (
              <p className="absolute inset-0 flex items-center justify-center text-slate-300">Opening camera…</p>
            )}

            {camera.status === 'error' && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-slate-200">
                <QrIcon className="h-10 w-10 text-slate-400" />
                <p>{camera.error} Enter the point's code below instead.</p>
              </div>
            )}

            {/* Guia visual: més petita al Pas 1 (QR) i més gran al Pas 2 (Producte) */}
            {camera.status === 'live' && step === 'scanning' && (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                <div className="aspect-square w-1/2 rounded-3xl border-4 border-white/80 shadow-[0_0_0_9999px_rgba(15,23,42,0.45)]" />
              </div>
            )}

            {camera.status === 'live' && step === 'capture_item' && (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                <div className="aspect-square w-3/4 rounded-3xl border-4 border-emerald-400/90 shadow-[0_0_0_9999px_rgba(15,23,42,0.35)]" />
              </div>
            )}

            {step === 'opening' && (
              <div className="absolute inset-0 flex items-center justify-center bg-slate-900/60 text-white">
                <span className="mr-3 h-6 w-6 animate-spin rounded-full border-2 border-white/40 border-t-white" />
                Opening session…
              </div>
            )}
          </div>

          <div className="space-y-4 p-5">
            {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

            {/* Controls del PAS 2 (Producte) */}
            {step === 'capture_item' && (
              <div className="space-y-3">
                <div className="flex items-center justify-between rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
                  <span className="truncate">
                    <strong>QR detectat:</strong> {scannedQr}
                  </span>
                  <button
                    type="button"
                    onClick={resetToQr}
                    className="ml-3 shrink-0 font-semibold text-emerald-700 hover:underline"
                  >
                    Canviar QR
                  </button>
                </div>

                <button
                  type="button"
                  onClick={handleCaptureProduct}
                  disabled={analyzing}
                  className="w-full rounded-xl bg-brand-600 px-4 py-3 text-base font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50"
                >
                  {analyzing ? 'Analitzant producte…' : 'Fer foto i classificar producte'}
                </button>
              </div>
            )}

            {/* Previsualització de la imatge 224x224 que entra al YOLO */}
            {debugScan && (
              <div className="mt-4 flex items-center gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4">
                <img
                  src={debugScan.previewUrl}
                  alt="Vista del model YOLO"
                  className="h-28 w-28 rounded-lg border border-slate-300 object-cover"
                />
                <div className="text-sm">
                  <p className="font-semibold text-slate-900">
                    YOLO: {debugScan.category} ({(debugScan.confidence * 100).toFixed(1)}%)
                  </p>
                  <p className="mt-1 break-all text-slate-600">
                    <strong>QR:</strong> {debugScan.qr}
                  </p>
                </div>
              </div>
            )}

            {/* Entrada manual només visible al Pas 1 */}
            {step === 'scanning' && (
              manualOpen ? (
                <ManualEntry disabled={false} onSubmit={(id) => { setScannedQr(id); setStep('capture_item') }} />
              ) : (
                <button onClick={() => setManualOpen(true)} className="text-sm font-medium text-slate-600 hover:underline">
                  Can't scan? Enter the code instead
                </button>
              )
            )}
          </div>
        </div>
      )}

      {step === 'session' && session && (
        <SessionPanel session={session} point={point} onEnd={endSession} />
      )}

      {step === 'ended' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
          <p className="text-lg font-semibold text-slate-900">
            {endReason === 'expired' ? 'Your session has expired' : 'Session closed'}
          </p>
          <p className="mt-1 text-slate-600">Accepted items and their rewards appear in your history.</p>
          <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:justify-center">
            <button onClick={restart} className="rounded-lg border border-slate-300 px-4 py-2.5 font-medium hover:bg-slate-50">
              Scan again
            </button>
            <Link to="/history" className="rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white hover:bg-brand-700">
              View history
            </Link>
          </div>
        </div>
      )}
    </div>
  )
}

function ManualEntry({ disabled, onSubmit }: { disabled: boolean; onSubmit(pointId: string): void }) {
  const [code, setCode] = useState('')
  const [invalid, setInvalid] = useState(false)

  function submit(e: FormEvent) {
    e.preventDefault()
    const pointId = parsePointId(code)
    setInvalid(!pointId)
    if (pointId) onSubmit(pointId)
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <label htmlFor="pointCode" className="block text-sm font-medium text-slate-700">Recycling point code</label>
      <div className="flex gap-2">
        <input id="pointCode" value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false}
          placeholder="e.g. 731721ef-ec73-4ade-b48d-74f8afa4a6af" autoComplete="off"
          className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2.5 font-mono text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-200" />
        <button type="submit" disabled={disabled}
          className="shrink-0 rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
          Open
        </button>
      </div>
      <p className={`text-xs ${invalid ? 'text-red-600' : 'text-slate-500'}`}>
        {invalid ? "That doesn't look like a point code." : 'The code is printed under the QR on the machine.'}
      </p>
    </form>
  )
}

function SessionPanel({ session, point, onEnd }: {
  session: RecyclingSession
  point: Entity | null
  onEnd(reason: 'closed' | 'expired'): void
}) {
  const remaining = useCountdown(session.expiresAt)
  const [closing, setClosing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (remaining === 0) onEnd('expired')
  }, [remaining, onEnd])

  async function close() {
    setClosing(true)
    setError(null)
    try {
      await closeRecyclingSession(session.sessionId)
      onEnd('closed')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server')
      setClosing(false)
    }
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="bg-gradient-to-br from-brand-600 to-emerald-800 p-6 text-white">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold ring-1 ring-white/25">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-300" /> Session open
            </span>
            <h2 className="mt-3 text-2xl font-bold">{point?.name ?? 'Recycling point'}</h2>
            {point?.location && <p className="mt-0.5 text-brand-50/85">{point.location}</p>}
          </div>
          <div className="shrink-0 text-right">
            <p className="flex items-center justify-end gap-1 text-xs text-brand-50/80"><ClockIcon className="h-3.5 w-3.5" /> Time left</p>
            <p className="text-4xl font-bold tabular-nums">{formatCountdown(remaining)}</p>
          </div>
        </div>
      </div>

      <div className="space-y-5 p-6">
        <ol className="space-y-3">
          {[
            'Drop your items into the machine one at a time.',
            'The machine identifies each item and checks it against its digital product passport.',
            'Accepted items earn ECO tokens, sent to your wallet.',
          ].map((text, i) => (
            <li key={text} className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-100 text-sm font-semibold text-brand-800">{i + 1}</span>
              <span className="text-slate-700">{text}</span>
            </li>
          ))}
        </ol>
        {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
        <div className="flex flex-col gap-3 sm:flex-row">
          <button onClick={close} disabled={closing}
            className="flex-1 rounded-lg border border-slate-300 px-4 py-2.5 font-medium hover:bg-slate-50 disabled:opacity-50">
            {closing ? 'Closing…' : "I'm done, close session"}
          </button>
          <Link to="/history" className="flex-1 rounded-lg bg-brand-600 px-4 py-2.5 text-center font-semibold text-white hover:bg-brand-700">
            View history
          </Link>
        </div>
      </div>
    </div>
  )
}