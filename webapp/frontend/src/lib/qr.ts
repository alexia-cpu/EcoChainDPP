const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i

/**
 * Recycling point id from the text of its QR code. The contract doesn't fix the QR format,
 * so we take the first UUID found: a bare id, a URL or the point's did:web all work.
 */
export function parsePointId(text: string): string | null {
  return text.match(UUID)?.[0].toLowerCase() ?? null
}
