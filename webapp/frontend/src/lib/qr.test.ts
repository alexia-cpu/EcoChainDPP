import { describe, expect, it } from 'vitest'
import { parsePointId } from './qr'

const ID = '731721ef-ec73-4ade-b48d-74f8afa4a6af'

describe('parsePointId', () => {
  it('accepts a bare UUID', () => {
    expect(parsePointId(ID)).toBe(ID)
  })
  it('finds the UUID inside a did:web or URL and lowercases it', () => {
    expect(parsePointId(`did:web:api.ecochain.local:v1:entities:${ID}`)).toBe(ID)
    expect(parsePointId(`https://app.ecochain.local/points/${ID.toUpperCase()}?x=1`)).toBe(ID)
  })
  it('returns null when there is no UUID', () => {
    expect(parsePointId('hello world')).toBeNull()
    expect(parsePointId('')).toBeNull()
  })
})
