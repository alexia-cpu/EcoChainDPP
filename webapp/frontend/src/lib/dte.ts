import { parseDppId } from './qr'

/** The JWT payload, or null if it isn't a JWT with a JSON payload. Not verified: PT2 does that. */
function payload(jwt: string): Record<string, unknown> | null {
  const part = jwt.trim().split('.')[1]
  if (!part) return null
  try {
    const b64 = part.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(part.length / 4) * 4, '=')
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
    const value: unknown = JSON.parse(new TextDecoder().decode(bytes))
    return value !== null && typeof value === 'object' ? (value as Record<string, unknown>) : null
  } catch {
    return null
  }
}

/**
 * The DPP a signed event (DTE) is about: its ObjectEvent's epcList holds the package's productId
 * (the QR URL, …/dpp/{uuid}); failing that, the credential id (…/dpp/{uuid}/events/…).
 */
export function dteDppId(jwt: string): string | null {
  const vc = payload(jwt)
  if (!vc) return null
  const subject = Array.isArray(vc.credentialSubject) ? vc.credentialSubject[0] : vc.credentialSubject
  const epc = (subject as { epcList?: unknown } | undefined)?.epcList
  const fromEpc = Array.isArray(epc) && typeof epc[0] === 'string' ? parseDppId(epc[0]) : null
  return fromEpc ?? (typeof vc.id === 'string' ? parseDppId(vc.id) : null)
}
