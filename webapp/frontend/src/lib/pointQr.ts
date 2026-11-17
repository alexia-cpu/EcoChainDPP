import QRCode from 'qrcode'

/** A QR code, as SVG text, that encodes `text` exactly. */
export function qrSvg(text: string): Promise<string> {
  return QRCode.toString(text, { type: 'svg', margin: 1, errorCorrectionLevel: 'M' })
}

/** The QR a citizen scans in /scan to open a recycling session at a point: just its entity id. */
export function pointQrSvg(entityId: string): Promise<string> {
  return qrSvg(entityId)
}
