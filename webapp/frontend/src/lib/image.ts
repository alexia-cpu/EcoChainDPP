const MAX_SIDE = 1280
const JPEG_QUALITY = 0.85

/** Size that fits the longest side within `max`, keeping the aspect ratio. Never upscales. */
export function fitWithin(w: number, h: number, max = MAX_SIDE): { width: number; height: number } {
  const scale = Math.min(1, max / Math.max(w, h))
  return { width: Math.round(w * scale), height: Math.round(h * scale) }
}

/** Draws `source` at w×h and encodes it as JPEG (≈150–500 KB at 1280 px). */
export function toJpeg(source: CanvasImageSource, w: number, h: number): Promise<Blob> {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  canvas.getContext('2d')!.drawImage(source, 0, 0, w, h)
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('Could not encode the photo'))), 'image/jpeg', JPEG_QUALITY),
  )
}
