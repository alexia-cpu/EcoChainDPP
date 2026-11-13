import { describe, expect, it } from 'vitest'
import { WASTE_STREAMS, flattenLeaves, percent, rows, statusLabel, unitLabel } from './dpp'

describe('dpp helpers', () => {
  it('flattens leaves by path, with array indexes', () => {
    expect(flattenLeaves({ a: { b: [{ c: 1 }, { c: 2 }] }, d: 'x' })).toEqual([
      { label: 'a.b[0].c', value: '1' },
      { label: 'a.b[1].c', value: '2' },
      { label: 'd', value: 'x' },
    ])
  })

  it('drops empty values from rows but keeps zero', () => {
    expect(rows([['A', null], ['B', ''], ['C', 0], ['D', 'y'], ['E', undefined]])).toEqual([
      { label: 'C', value: '0' },
      { label: 'D', value: 'y' },
    ])
  })

  it('labels units, statuses, percentages and containers', () => {
    expect(unitLabel('GRM')).toBe('g')
    expect(unitLabel('MLT')).toBe('ml')
    expect(unitLabel('KGM')).toBe('kg')
    expect(unitLabel('XYZ')).toBe('XYZ')
    expect(percent(0.25)).toBe('25 %')
    expect(percent(0.9)).toBe('90 %')
    expect(statusLabel('IN_STORE')).toBe('In store')
    expect(statusLabel('RECYCLED')).toBe('Recycled')
    expect(WASTE_STREAMS.YELLOW.label).toBe('Yellow bin (plastics and cans)')
    expect(WASTE_STREAMS.CLEAN_POINT.label).toBe('Recycling point')
  })
})
