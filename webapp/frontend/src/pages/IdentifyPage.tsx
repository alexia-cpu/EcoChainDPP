import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { identifyProduct } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { CameraIcon } from '../components/icons'
import { identifyErrorMessage } from '../features/identify/identifyError'
import { PointScanner } from '../features/identify/PointScanner'
import { useCamera } from '../features/scan/useCamera'
import { fitWithin, toJpeg } from '../lib/image'

/**
 * Recycling point staff scan the item's QR (the model classifies the same frame) and register it in
 * /recycle. Everyone else: photo of a product → ML → its passport (on hold until the team decides).
 */
export function IdentifyPage() {
  const { user } = useAuth()
  if (!user?.roles.includes('RECYCLING_POINT')) return <PhotoIdentify />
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

/** The citizen's path, unchanged: a photo goes to the bridge's ML route and opens the passport. */
function PhotoIdentify() {
  const camera = useCamera()
  const { start, stop, videoRef } = camera
  const navigate = useNavigate()
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    start()
    return stop
  }, [start, stop])

  async function send(source: CanvasImageSource, width: number, height: number) {
    setError(null)
    setSending(true)
    try {
      const size = fitWithin(width, height)
      const photo = await toJpeg(source, size.width, size.height)
      const { dppId } = await identifyProduct(photo)
      navigate(`/dpp/${encodeURIComponent(dppId)}`)
    } catch (err) {
      setError(identifyErrorMessage(err))
      setSending(false)
    }
  }

  function takePhoto() {
    const video = videoRef.current
    if (!video || !video.videoWidth) return
    send(video, video.videoWidth, video.videoHeight)
  }

  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    try {
      const bitmap = await createImageBitmap(file)
      await send(bitmap, bitmap.width, bitmap.height)
      bitmap.close()
    } catch {
      setError("That file couldn't be read as an image.")
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Identify a product</h1>
          <p className="text-slate-600">Take a photo of the product with its QR code in view to see its passport.</p>
        </div>
        <Link to="/" className="shrink-0 text-sm font-medium text-slate-600 hover:underline">Back</Link>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="relative aspect-[4/3] bg-slate-900">
          <video ref={videoRef} playsInline muted className="h-full w-full object-cover" />
          {camera.status === 'starting' && (
            <p className="absolute inset-0 flex items-center justify-center text-slate-300">Opening camera…</p>
          )}
          {camera.status === 'error' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-slate-200">
              <CameraIcon className="h-10 w-10 text-slate-400" />
              <p>{camera.error} Upload a photo instead.</p>
            </div>
          )}
          {sending && (
            <div className="absolute inset-0 flex items-center justify-center bg-slate-900/60 text-white">
              <span className="mr-3 h-6 w-6 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              Identifying…
            </div>
          )}
        </div>

        <div className="space-y-4 p-5">
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <div className="flex flex-col gap-3 sm:flex-row">
            <button type="button" onClick={takePhoto} disabled={sending || camera.status !== 'live'}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
              <CameraIcon className="h-5 w-5" /> Take photo
            </button>
            <button type="button" onClick={() => fileInput.current?.click()} disabled={sending}
              className="flex-1 rounded-lg border border-slate-300 px-4 py-2.5 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
              Upload a photo instead
            </button>
            <input ref={fileInput} type="file" accept="image/*" className="hidden" onChange={onFile} />
          </div>
        </div>
      </div>
    </div>
  )
}
