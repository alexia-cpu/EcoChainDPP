import { describe, expect, it } from 'vitest'
import { dteDppId } from './dte'

const ID = '3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a41'
const b64url = (o: unknown) =>
  btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(o)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const jwt = (payload: unknown) => `${b64url({ alg: 'ES256K', typ: 'vc+jwt' })}.${b64url(payload)}.sig`

describe('dteDppId', () => {
  it("takes the DPP from the event's epcList", () => {
    const vc = { id: 'urn:x', name: 'Recepción — Cal Jordi', credentialSubject: [{ epcList: [`https://app.example/dpp/${ID}`] }] }
    expect(dteDppId(`${jwt(vc)}\n`)).toBe(ID)
  })
  it('falls back to the credential id', () => {
    expect(dteDppId(jwt({ id: `https://api.ecochain.local/v1/dpp/${ID.toUpperCase()}/events/1`, credentialSubject: [{}] }))).toBe(ID)
  })
  it('returns null for anything else', () => {
    expect(dteDppId('not a jwt')).toBeNull()
    expect(dteDppId('a.%%%.c')).toBeNull()
    expect(dteDppId(jwt({ credentialSubject: [{ epcList: ['nope'] }] }))).toBeNull()
  })
})
