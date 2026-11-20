const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i

/**
 * Recycling point id from the text of its QR code. The contract doesn't fix the QR format,
 * so we take the first UUID found: a bare id, a URL or the point's did:web all work.
 */
export function parsePointId(text: string): string | null {
  return text.match(UUID)?.[0].toLowerCase() ?? null
}

const DPP_PATH = /\/dpp\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/i

/** DPP id from the QR printed on a package: the product URL ends in /dpp/{uuid}. */
export function parseDppId(text: string): string | null {
  return text.match(DPP_PATH)?.[1].toLowerCase() ?? null
}
