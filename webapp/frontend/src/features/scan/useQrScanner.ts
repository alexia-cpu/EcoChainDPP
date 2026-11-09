import jsQR from 'jsqr'
import { useEffect, useRef } from 'react'
import type { Camera } from './useCamera'

const SCAN_INTERVAL_MS = 250

/** Decodes QR codes from the live camera and calls onCode with each new text found. */
export function useQrScanner(camera: Camera, active: boolean, onCode: (text: string) => void) {
  const onCodeRef = useRef(onCode)
  onCodeRef.current = onCode
  const { status, grabFrame } = camera

  useEffect(() => {
    if (!active || status !== 'live') return
    let last = ''
    const timer = setInterval(() => {
      const frame = grabFrame()
      if (!frame) return
      const code = jsQR(frame.data, frame.width, frame.height, { inversionAttempts: 'dontInvert' })
      if (code?.data && code.data !== last) {
        last = code.data
        onCodeRef.current(code.data)
      }
    }, SCAN_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [active, status, grabFrame])
}
