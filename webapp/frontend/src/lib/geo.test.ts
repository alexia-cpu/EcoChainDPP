import { describe, expect, it } from 'vitest'
import { CAMPUS_NORD, formatDistance, haversineMeters, sortByDistance } from './geo'

describe('geo', () => {
  it('measures Campus Nord to Plaça de Catalunya at about 4.76 km', () => {
    const d = haversineMeters(CAMPUS_NORD, { lat: 41.387, lng: 2.17 })
    expect(Math.abs(d - 4760)).toBeLessThan(50)
  })

  it('sorts points nearest first and attaches the distance', () => {
    const far = { id: 'far', lat: 41.4, lng: 2.17 }
    const near = { id: 'near', lat: 41.3895, lng: 2.1135 }
    const sorted = sortByDistance(CAMPUS_NORD, [far, near])
    expect(sorted.map((p) => p.id)).toEqual(['near', 'far'])
    expect(sorted[0].distanceMeters).toBeLessThan(100)
  })

  it('formats metres below 1 km and kilometres above', () => {
    expect(formatDistance(350)).toBe('350 m')
    expect(formatDistance(1234)).toBe('1.2 km')
  })
})
