import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'

export type CameraStatus = 'idle' | 'starting' | 'live' | 'error'

export interface Camera {
  videoRef: RefObject<HTMLVideoElement | null>
  status: CameraStatus
  error: string | null
  start(): Promise<void>
  stop(): void
  /** The current video frame, downscaled to at most 640px wide, or null if not live yet. */
  grabFrame(): ImageData | null
}

export function useCamera(): Camera {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  // Bumped on every start/stop so a getUserMedia call that resolves late can tell it is stale.
  const generation = useRef(0)
  const [status, setStatus] = useState<CameraStatus>('idle')
  const [error, setError] = useState<string | null>(null)

  const stop = useCallback(() => {
    generation.current++
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    setStatus('idle')
  }, [])

  const start = useCallback(async () => {
    const gen = ++generation.current
    setError(null)
    if (!navigator.mediaDevices?.getUserMedia) {
      setStatus('error')
      setError('Camera not available in this browser (it needs HTTPS or localhost).')
      return
    }
    setStatus('starting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false,
      })
      if (gen !== generation.current) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play().catch(() => {})
      }
      setStatus('live')
    } catch (err) {
      if (gen !== generation.current) return
      setStatus('error')
      setError(
        err instanceof DOMException && err.name === 'NotAllowedError'
          ? 'Camera permission was denied.'
          : 'No camera could be opened.',
      )
    }
  }, [])

  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  const grabFrame = useCallback(() => {
    const video = videoRef.current
    if (!video || !video.videoWidth || video.readyState < 2) return null
    const scale = Math.min(1, 640 / video.videoWidth)
    const width = Math.round(video.videoWidth * scale)
    const height = Math.round(video.videoHeight * scale)
    canvasRef.current ??= document.createElement('canvas')
    const canvas = canvasRef.current
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d', { willReadFrequently: true })!
    ctx.drawImage(video, 0, 0, width, height)
    return ctx.getImageData(0, 0, width, height)
  }, [])

  useEffect(() => stop, [stop])

  return { videoRef, status, error, start, stop, grabFrame }
}
