import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PointScanner } from './PointScanner'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

// The camera and the QR reader need a real browser: these stand-ins hand the page a frame and a QR.
const h = vi.hoisted(() => ({
  classify: null as null | ((frame: unknown) => Promise<unknown>),
  onCode: (_text: string) => {},
  frame: { width: 2, height: 2, data: new Uint8ClampedArray(16) },
}))
vi.mock('./classifier', () => ({ get classify() { return h.classify } }))
vi.mock('../scan/useCamera', () => {
  const camera = { videoRef: { current: null }, status: 'live', error: null, start: async () => {}, stop: () => {}, grabFrame: () => h.frame }
  return { useCamera: () => camera }
})
vi.mock('../scan/useQrScanner', () => ({
  useQrScanner: (_camera: unknown, _active: boolean, onCode: (text: string) => void) => { h.onCode = onCode },
}))

const QR = 'https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12'
const classification = { materialCategory: 'plastic', confidence: 0.93, modelVersion: 'v1' }

function ShowState() {
  return <pre id="state">{JSON.stringify(useLocation().state)}</pre>
}

let container: HTMLDivElement
beforeEach(() => { h.classify = null })
afterEach(() => container?.remove())

async function render() {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () =>
    createRoot(container).render(
      <MemoryRouter initialEntries={['/identify']}>
        <Routes>
          <Route path="/identify" element={<PointScanner />} />
          <Route path="/recycle" element={<ShowState />} />
        </Routes>
      </MemoryRouter>,
    ),
  )
  return container
}

/** Step 2: the operator steps back and takes the photo of the whole item. */
async function capture(el: HTMLElement) {
  const button = [...el.querySelectorAll('button')].find((b) => b.textContent?.includes('Take photo'))
  expect(button).toBeDefined()
  await act(async () => button!.click())
}

describe('PointScanner', () => {
  it('reading a QR only moves to the photo step: nothing is classified yet', async () => {
    let calls = 0
    h.classify = async () => { calls++; return classification }
    const el = await render()
    await act(async () => h.onCode(QR))
    expect(el.textContent).toContain(QR)
    expect(el.textContent).toContain('Take photo')
    expect(calls).toBe(0)
    expect(el.querySelector('#state')).toBeNull()
  })

  it('with no classifier, the photo shows "not available" and does not navigate', async () => {
    const el = await render()
    await act(async () => h.onCode(QR))
    await capture(el)
    expect(el.textContent).toContain("Product recognition isn't available yet.")
    expect(el.textContent).toContain(QR)
    expect(el.querySelector('#state')).toBeNull()
  })

  it('with a classifier, the photo goes to /recycle with the QR text, the classification and a key', async () => {
    const seen: unknown[] = []
    h.classify = async (frame) => { seen.push(frame); return classification }
    const el = await render()
    await act(async () => h.onCode(QR))
    await capture(el)
    expect(seen).toEqual([h.frame])
    const state = JSON.parse(el.querySelector('#state')!.textContent!)
    expect(state.productId).toBe(QR)
    expect(state.classification).toEqual(classification)
    expect(state.idempotencyKey).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('a failing classifier shows the error and stays on the photo step', async () => {
    h.classify = async () => { throw new Error('Model not loaded') }
    const el = await render()
    await act(async () => h.onCode(QR))
    await capture(el)
    expect(el.textContent).toContain('Model not loaded')
    expect(el.textContent).toContain('Take photo')
    expect(el.querySelector('#state')).toBeNull()
  })

  it('"Change QR" goes back to reading a QR', async () => {
    const el = await render()
    await act(async () => h.onCode(QR))
    const change = [...el.querySelectorAll('button')].find((b) => b.textContent === 'Change QR')!
    await act(async () => change.click())
    expect(el.textContent).toContain('Step 1')
    expect(el.textContent).not.toContain(QR)
  })
})
