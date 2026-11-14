import { useEffect, useState } from 'react'
import { QrIcon } from '../../components/icons'
import { pointQrSvg } from '../../lib/pointQr'

/** Shown to recycling point staff: the point's own QR, on screen, for citizens to scan. */
export function PointQrCard({ entityId }: { entityId: string }) {
  const [src, setSrc] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    pointQrSvg(entityId).then((svg) => {
      if (live) setSrc(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`)
    })
    return () => {
      live = false
    }
  }, [entityId])

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-center gap-3">
        <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
          <QrIcon className="h-7 w-7" />
        </span>
        <div>
          <h2 className="text-xl font-bold text-slate-900">Your point's QR</h2>
          <p className="text-sm text-slate-500">Citizens scan it with the app to start recycling here.</p>
        </div>
      </div>
      <div className="mt-5 flex flex-col items-center">
        {src ? (
          <img src={src} alt="QR code of this recycling point" className="aspect-square w-full max-w-72 rounded-xl ring-1 ring-slate-200" />
        ) : (
          <div className="aspect-square w-full max-w-72 animate-pulse rounded-xl bg-slate-100" />
        )}
        <p className="mt-3 font-mono text-xs break-all text-slate-500">{entityId}</p>
      </div>
    </section>
  )
}
