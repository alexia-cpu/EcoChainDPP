import { useEffect, useMemo, useRef, useState } from 'react'
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import type { CircleMarker as LeafletCircleMarker } from 'leaflet'
import { CATEGORY_STYLES, CategoryBadge } from '../../components/CategoryBadge'
import { MapPinIcon } from '../../components/icons'
import { CAMPUS_NORD, formatDistance, sortByDistance, type LatLng } from '../../lib/geo'
import { RECYCLING_POINTS } from './points'

type Origin = { position: LatLng; source: 'device' | 'campus' }

function useOrigin(): Origin | null {
  const [origin, setOrigin] = useState<Origin | null>(null)
  useEffect(() => {
    const fallback = () => setOrigin({ position: CAMPUS_NORD, source: 'campus' })
    if (!navigator.geolocation) return fallback()
    navigator.geolocation.getCurrentPosition(
      (pos) => setOrigin({ position: { lat: pos.coords.latitude, lng: pos.coords.longitude }, source: 'device' }),
      fallback,
      { timeout: 5000, maximumAge: 60_000 },
    )
  }, [])
  return origin
}

function directionsUrl(p: LatLng) {
  return `https://www.openstreetmap.org/directions?to=${p.lat},${p.lng}`
}

function Recenter({ center }: { center: LatLng }) {
  const map = useMap()
  useEffect(() => {
    map.setView([center.lat, center.lng])
  }, [map, center])
  return null
}

export function RecyclingPointsSection() {
  const origin = useOrigin()
  const nearestRef = useRef<LeafletCircleMarker | null>(null)

  const sorted = useMemo(() => (origin ? sortByDistance(origin.position, RECYCLING_POINTS) : []), [origin])
  const nearest = sorted[0]

  useEffect(() => {
    // Leaflet needs the marker mounted before its popup can open.
    const t = setTimeout(() => nearestRef.current?.openPopup(), 300)
    return () => clearTimeout(t)
  }, [nearest?.id])

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
        <div className="flex items-center gap-3">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-700">
            <MapPinIcon className="h-6 w-6" />
          </span>
          <div>
            <h2 className="text-xl font-bold text-slate-900">Nearest recycling points</h2>
            <p className="text-sm text-slate-500">
              {origin?.source === 'campus'
                ? 'Distances from Campus Nord (location unavailable)'
                : 'Based on your current location'}
            </p>
          </div>
        </div>
        {nearest && (
          <p className="rounded-full bg-brand-50 px-3 py-1 text-sm text-brand-800">
            Nearest: <span className="font-semibold">{nearest.name}</span> · {formatDistance(nearest.distanceMeters)}
          </p>
        )}
      </div>

      {!origin && (
        <div className="flex h-[380px] items-center justify-center rounded-xl bg-slate-100 text-slate-500">Finding your location…</div>
      )}

      {origin && (
        <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
          <div className="relative z-0 h-[380px] overflow-hidden rounded-xl ring-1 ring-slate-200">
            <MapContainer center={[origin.position.lat, origin.position.lng]} zoom={13} scrollWheelZoom={false}
              className="h-full w-full">
              <Recenter center={origin.position} />
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · Punts verds: <a href="https://opendata-ajuntament.barcelona.cat/data/dataset/punts-verds">Open Data BCN</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <CircleMarker center={[origin.position.lat, origin.position.lng]} radius={9}
                pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#2563eb', fillOpacity: 1 }}>
                <Popup>{origin.source === 'device' ? 'You are here' : 'Campus Nord'}</Popup>
              </CircleMarker>
              {sorted.map((p) => {
                const isNearest = p.id === nearest?.id
                return (
                  <CircleMarker key={p.id} center={[p.lat, p.lng]} radius={isNearest ? 13 : 9}
                    ref={isNearest ? nearestRef : undefined}
                    pathOptions={{
                      color: isNearest ? '#047857' : '#ffffff', weight: isNearest ? 4 : 2,
                      fillColor: CATEGORY_STYLES[p.types[0]].color, fillOpacity: 0.9,
                    }}>
                    <Popup>
                      <strong>{p.name}</strong>
                      <br />
                      {p.address}
                      <br />
                      {formatDistance(p.distanceMeters)} away
                    </Popup>
                  </CircleMarker>
                )
              })}
            </MapContainer>
          </div>

          <ol className="max-h-[380px] space-y-2 overflow-y-auto pr-1">
            {sorted.map((p, i) => (
              <li key={p.id}
                className={`rounded-xl border p-3 ${i === 0 ? 'border-brand-300 bg-brand-50/60' : 'border-slate-200'}`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900">{p.name}</p>
                    <p className="truncate text-xs text-slate-500">{p.address}</p>
                  </div>
                  <span className="shrink-0 text-sm font-semibold text-brand-700 tabular-nums">
                    {formatDistance(p.distanceMeters)}
                  </span>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-1">
                  {p.types.map((t) => <CategoryBadge key={t} category={t} />)}
                  <a href={directionsUrl(p)} target="_blank" rel="noreferrer"
                    className="ml-auto text-xs font-medium text-brand-700 hover:underline">
                    Directions →
                  </a>
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  )
}
