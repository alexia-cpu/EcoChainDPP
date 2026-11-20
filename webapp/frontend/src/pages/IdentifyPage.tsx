import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { QrIcon } from '../components/icons'
import { PointScanner } from '../features/identify/PointScanner'
import { useCamera } from '../features/scan/useCamera'
import { useQrScanner } from '../features/scan/useQrScanner'
import { parseDppId } from '../lib/qr'

/**
 * Recycling point staff scan the item's QR (the model classifies the same frame) and register it in
 * /recycle. Citizens scan the QR on a package to open its passport.
 */
export function IdentifyPage() {
  const { user } = useAuth()
  if (!user?.roles.includes('RECYCLING_POINT')) return <PackageScanner />
  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Scan an item</h1>
          <p className="text-slate-600">Point the camera at the QR code of the item the citizen hands in.</p>
        </div>
        <Link to="/" className="shrink-0 text-sm font-medium text-slate-600 hover:underline">Back</Link>
      </div>
      <PointScanner />
    </div>
  )
}

/** The citizen's path: the QR printed on the package opens its public passport (/dpp/{id}). */
function PackageScanner() {
  const camera = useCamera()
  const { start, stop } = camera
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    start()
    return stop
  }, [start, stop])

  useQrScanner(camera, true, (text) => {
    const dppId = parseDppId(text)
    if (dppId) navigate(`/dpp/${dppId}`)
    else setError("This QR code isn't a product passport. Look for the EcoChain code on the package.")
  })

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Scan a package</h1>
          <p className="text-slate-600">Point your camera at the QR code on the package to see its passport.</p>
        </div>
        <Link to="/" className="shrink-0 text-sm font-medium text-slate-600 hover:underline">Back</Link>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="relative aspect-[4/3] bg-slate-900">
          <video ref={camera.videoRef} playsInline muted className="h-full w-full object-cover" />
          {camera.status === 'starting' && (
            <p className="absolute inset-0 flex items-center justify-center text-slate-300">Opening camera…</p>
          )}
          {camera.status === 'error' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-slate-200">
              <QrIcon className="h-10 w-10 text-slate-400" />
              <p>{camera.error}</p>
            </div>
          )}
          {camera.status === 'live' && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <div className="aspect-square w-1/2 rounded-3xl border-4 border-white/80 shadow-[0_0_0_9999px_rgba(15,23,42,0.45)]" />
            </div>
          )}
        </div>
        {error && (
          <div className="p-5">
            <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
          </div>
        )}
      </div>
    </div>
  )
}
