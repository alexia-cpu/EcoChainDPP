import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { QrIcon } from '../../components/icons'
import type { RecycleState } from '../../pages/RecyclePage'
import { useCamera } from '../scan/useCamera'
import { useQrScanner } from '../scan/useQrScanner'
import { classify } from './classifier'

type Step = 'scan_qr' | 'capture_item'

/**
 * Pas 1: Llegeix el QR de l'envàs en directe.
 * Pas 2: Demana allunyar la càmera per fer una foto general de l'objecte i el classifica amb YOLO.
 * Finalment navega a /recycle amb el QR i la classificació per registrar el dipòsit.
 */
export function PointScanner() {
  const camera = useCamera()
  const { start, stop, videoRef, status, error: cameraError, grabFrame } = camera
  const navigate = useNavigate()

  const [step, setStep] = useState<Step>('scan_qr')
  const [scannedQr, setScannedQr] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    start()
    return stop
  }, [start, stop])

  // PAS 1: Llegim només el codi QR de l'envàs i passem al segon pas
  useQrScanner(camera, step === 'scan_qr' && !busy, (text) => {
    setMessage(null)
    setScannedQr(text)
    setStep('capture_item')
  })

  // PAS 2: L'operari allunya el mòbil perquè es vegi el producte sencer i fa la foto
  async function handleCaptureAndClassify() {
    if (!scannedQr || busy) return
    if (!classify) {
      setMessage("Product recognition isn't available yet.")
      return
    }

    const frame = grabFrame()
    if (!frame) {
      setMessage("Couldn't capture a frame from the camera. Try again.")
      return
    }

    setBusy(true)
    setMessage(null)
    try {
      const classification = await classify(frame)
      const state: RecycleState = {
        productId: scannedQr,
        classification,
        idempotencyKey: crypto.randomUUID(),
      }
      navigate('/recycle', { state })
    } catch (err) {
      setMessage(err instanceof Error && err.message ? err.message : "The item couldn't be recognised. Try again.")
    } finally {
      setBusy(false)
    }
  }

  function resetQr() {
    setScannedQr(null)
    setMessage(null)
    setStep('scan_qr')
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="relative aspect-[4/3] bg-slate-900">
        <video ref={videoRef} playsInline muted className="h-full w-full object-cover" />

        {status === 'starting' && (
          <p className="absolute inset-0 flex items-center justify-center text-slate-300">Opening camera…</p>
        )}

        {status === 'error' && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-slate-200">
            <QrIcon className="h-10 w-10 text-slate-400" />
            <p>{cameraError}</p>
          </div>
        )}

        {/* Requadre petit per enfocar el QR */}
        {status === 'live' && step === 'scan_qr' && !busy && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="aspect-square w-1/2 rounded-3xl border-4 border-white/80 shadow-[0_0_0_9999px_rgba(15,23,42,0.45)]" />
          </div>
        )}

        {/* Requadre gran verd per enquadrar tot el producte sencer */}
        {status === 'live' && step === 'capture_item' && !busy && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="aspect-square w-3/4 rounded-3xl border-4 border-emerald-400/90 shadow-[0_0_0_9999px_rgba(15,23,42,0.35)]" />
          </div>
        )}

        {busy && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-900/60 text-white">
            <span className="mr-3 h-6 w-6 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            Recognising the item…
          </div>
        )}
      </div>

      <div className="space-y-3 p-5">
        {message && (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {message}
          </p>
        )}

        {step === 'scan_qr' && (
          <p className="text-sm text-slate-600">
            <strong>Step 1:</strong> Hold the item with its QR code inside the frame.
          </p>
        )}

        {step === 'capture_item' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
              <span className="truncate">
                <strong>QR read:</strong> <span className="font-mono">{scannedQr}</span>
              </span>
              <button
                type="button"
                onClick={resetQr}
                disabled={busy}
                className="ml-3 shrink-0 font-semibold text-emerald-700 hover:underline disabled:opacity-50"
              >
                Change QR
              </button>
            </div>

            <p className="text-sm text-slate-600">
              <strong>Step 2:</strong> Move back so the whole item fits inside the green frame, then capture it.
            </p>

            <button
              type="button"
              onClick={handleCaptureAndClassify}
              disabled={busy}
              className="w-full rounded-xl bg-brand-600 px-4 py-3 text-base font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50"
            >
              {busy ? 'Classifying…' : 'Take photo & classify item'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}