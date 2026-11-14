import QRCode from 'qrcode'

/** The QR a citizen scans in /scan to open a recycling session at a point: just its entity id. */
export function pointQrSvg(entityId: string): Promise<string> {
  return QRCode.toString(entityId, { type: 'svg', margin: 1, errorCorrectionLevel: 'M' })
}
