/** The photo couldn't be drawn or encoded on this device (nothing was sent). */
export class PhotoError extends Error {
  constructor(message = 'Could not prepare the photo') {
    super(message)
    this.name = 'PhotoError'
  }
}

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
  const ctx = canvas.getContext('2d')
  if (!ctx) return Promise.reject(new PhotoError())
  try {
    ctx.drawImage(source, 0, 0, w, h)
  } catch {
    return Promise.reject(new PhotoError())
  }
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new PhotoError())), 'image/jpeg', JPEG_QUALITY),
  )
}
