import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { QrIcon } from '../../components/icons'
import type { RecycleState } from '../../pages/RecyclePage'
import { useCamera } from '../scan/useCamera'
import { useQrScanner } from '../scan/useQrScanner'
import { classify } from './classifier'

/**
 * The recycling point's scanner: reads the item's QR live and classifies the same frame in the
 * browser. With both, /recycle registers the item. Nothing is sent from here.
 */
export function PointScanner() {
  const camera = useCamera()
  const { start, stop, videoRef, status, error: cameraError, grabFrame } = camera
  const navigate = useNavigate()
  const [message, setMessage] = useState<string | null>(null)
  const [lastQr, setLastQr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // A QR that failed is ignored until a different one is in view, so it isn't retried in a loop.
  const rejectedQr = useRef<string | null>(null)
  const working = useRef(false)

  useEffect(() => {
    start()
    return stop
  }, [start, stop])

  useQrScanner(camera, !busy, async (text) => {
    if (working.current || text === rejectedQr.current) return
    setLastQr(text)
    const fail = (msg: string) => {
      rejectedQr.current = text
      setMessage(msg)
    }
    if (!classify) return fail("Product recognition isn't available yet.")
    const frame = grabFrame()
    if (!frame) return
    working.current = true
    setBusy(true)
    setMessage(null)
    try {
      const classification = await classify(frame)
      const state: RecycleState = { productId: text, classification, idempotencyKey: crypto.randomUUID() }
      navigate('/recycle', { state })
    } catch (err) {
      fail(err instanceof Error && err.message ? err.message : "The item couldn't be recognised. Try again.")
    } finally {
      working.current = false
      setBusy(false)
    }
  })

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="relative aspect-[4/3] bg-slate-900">
        <video ref={videoRef} playsInline muted className="h-full w-full object-cover" />
        {status === 'starting' && <p className="absolute inset-0 flex items-center justify-center text-slate-300">Opening camera…</p>}
        {status === 'error' && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-slate-200">
            <QrIcon className="h-10 w-10 text-slate-400" />
            <p>{cameraError}</p>
          </div>
        )}
        {status === 'live' && !busy && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="aspect-square w-1/2 rounded-3xl border-4 border-white/80 shadow-[0_0_0_9999px_rgba(15,23,42,0.45)]" />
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
        {message && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{message}</p>}
        {lastQr && (
          <p className="text-xs text-slate-500">QR read: <span className="font-mono break-all text-slate-700">{lastQr}</span></p>
        )}
        {!message && !lastQr && <p className="text-sm text-slate-600">Hold the item with its QR code inside the frame.</p>}
      </div>
    </div>
  )
}
