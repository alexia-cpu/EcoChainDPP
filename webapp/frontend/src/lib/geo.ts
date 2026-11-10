export interface LatLng {
  lat: number
  lng: number
}

export const CAMPUS_NORD: LatLng = { lat: 41.389, lng: 2.113 }

const EARTH_RADIUS_M = 6_371_000

export function haversineMeters(a: LatLng, b: LatLng): number {
  const rad = (d: number) => (d * Math.PI) / 180
  const dLat = rad(b.lat - a.lat)
  const dLng = rad(b.lng - a.lng)
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2
  return 2 * EARTH_RADIUS_M * Math.asin(Math.sqrt(h))
}

export function sortByDistance<T extends LatLng>(origin: LatLng, points: T[]): (T & { distanceMeters: number })[] {
  return points
    .map((p) => ({ ...p, distanceMeters: haversineMeters(origin, p) }))
    .sort((a, b) => a.distanceMeters - b.distanceMeters)
}

export function formatDistance(m: number): string {
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`
}
