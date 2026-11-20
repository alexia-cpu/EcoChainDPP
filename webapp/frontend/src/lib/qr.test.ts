import { describe, expect, it } from 'vitest'
import { parseDppId, parsePointId } from './qr'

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

describe('parseDppId', () => {
  it('takes the id from the product URL on the package', () => {
    expect(parseDppId(`https://alana.shark-caiman.ts.net/dpp/${ID}`)).toBe(ID)
    expect(parseDppId(`https://id.ecochain.local/dpp/${ID.toUpperCase()} `)).toBe(ID)
  })
  it("ignores codes that aren't a DPP URL, such as a recycling point", () => {
    expect(parseDppId(ID)).toBeNull()
    expect(parseDppId(`did:web:api.ecochain.local:v1:entities:${ID}`)).toBeNull()
  })
})
