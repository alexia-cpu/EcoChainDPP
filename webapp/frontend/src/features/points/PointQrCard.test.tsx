import QRCode from 'qrcode'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'
import { pointQrSvg } from '../../lib/pointQr'
import { PointQrCard } from './PointQrCard'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const PUNT_VERD = '1b6f675f-765b-4971-b8d4-bc8fe279d84d'
let container: HTMLDivElement
afterEach(() => container?.remove())

describe('PointQrCard', () => {
  it('encodes exactly the point id, which /scan reads to open a session', async () => {
    const svg = await pointQrSvg(PUNT_VERD)
    expect(svg).toBe(await QRCode.toString(PUNT_VERD, { type: 'svg', margin: 1, errorCorrectionLevel: 'M' }))
  })

  it('shows the QR as an image with the point id below it', async () => {
    container = document.createElement('div')
    document.body.append(container)
    await act(async () => createRoot(container).render(<PointQrCard entityId={PUNT_VERD} />))
    const img = container.querySelector('img')!
    expect(img.getAttribute('src')).toMatch(/^data:image\/svg\+xml/)
    expect(img.getAttribute('alt')).toContain('QR')
    expect(container.textContent).toContain(PUNT_VERD)
    expect(container.textContent).toContain("Your point's QR")
  })
})
