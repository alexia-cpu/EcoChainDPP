import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setTokens } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import { DEMO_DPP } from '../features/dpp/fixtures'
import { RecyclePage } from './RecyclePage'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
const POINT = { userId: 'p', email: 'puntverd@ecochain.local', displayName: 'PuntVerd', accountType: 'ENTITY', roles: ['RECYCLING_POINT'], entityId: '1b6f675f-765b-4971-b8d4-bc8fe279d84d' }
const CITIZEN = { ...POINT, accountType: 'CITIZEN', roles: ['CITIZEN'], entityId: null }
const classification = { materialCategory: 'plastic', confidence: 0.93, modelVersion: 'v1' }
// The QR text, odd spacing included: it must reach PT2 exactly as read.
const QR = 'https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12 '
const STATE = { productId: QR, classification, idempotencyKey: 'key-from-scan' }

let container: HTMLDivElement
beforeEach(() => setTokens({ accessToken: 'acc', refreshToken: 'ref' }))
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
  setTokens(null)
})

function stub(onDeposit: (init: RequestInit) => Promise<Response>, me: object = POINT) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url === '/v1/users/me') return json(200, me)
    if (url === `/v1/dpp/${DEMO_DPP.dppId}`) return json(200, DEMO_DPP)
    if (url === '/v1/recycling/deposits') return onDeposit(init ?? {})
    throw new Error('unexpected ' + url)
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

async function render(state: unknown) {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () =>
    createRoot(container).render(
      <AuthProvider>
        <MemoryRouter initialEntries={[{ pathname: '/recycle', state }]}>
          <Routes>
            <Route path="/recycle" element={<RecyclePage />} />
            <Route path="/" element={<p>home</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    ),
  )
  return container
}

const button = (el: HTMLElement) =>
  [...el.querySelectorAll('button')].find((b) => /Mark as recycled|Registering/.test(b.textContent ?? '')) as HTMLButtonElement | undefined

describe('RecyclePage', () => {
  it("sends the QR text unchanged as productId, with the classification and the state's key", async () => {
    let body: unknown
    let key: string | null = null
    stub(async (init) => {
      body = JSON.parse(String(init.body))
      key = new Headers(init.headers).get('Idempotency-Key')
      return json(201, { result: 'ACCEPTED', dppId: DEMO_DPP.dppId })
    })
    const el = await render(STATE)
    expect(el.textContent).toContain(QR.trim())
    await act(async () => button(el)!.click())
    expect(body).toEqual({ productId: QR, classification })
    expect(key).toBe('key-from-scan')
  })

  it('shows the DPP from the dppId in the answer', async () => {
    stub(async () => json(201, { result: 'ACCEPTED', dppId: DEMO_DPP.dppId }))
    const el = await render(STATE)
    await act(async () => button(el)!.click())
    expect(el.textContent).toContain('Recycled. The citizen gets their ECO')
    expect(el.textContent).toContain('Agua mineral 500 ml')
    expect(el.textContent).toContain('Scan another item')
  })

  it('without state asks to scan the item again and calls nothing', async () => {
    const fetchMock = stub(async () => json(201, {}))
    const el = await render(null)
    expect(el.textContent).toContain('Scan the item again')
    expect(el.querySelector('a[href="/identify"]')).not.toBeNull()
    expect(button(el)).toBeUndefined()
    expect(fetchMock.mock.calls.some(([u]) => String(u) === '/v1/recycling/deposits')).toBe(false)
  })

  it('after a rejection offers to scan again', async () => {
    stub(async () => json(201, { result: 'REJECTED', reasons: ['TYPE_MISMATCH'], dppId: DEMO_DPP.dppId }))
    const el = await render(STATE)
    await act(async () => button(el)!.click())
    expect(el.textContent).toContain("Material didn't match the product passport")
    expect(el.textContent).toContain('Scan the item again')
    expect(button(el)).toBeUndefined()
  })

  it('after a session conflict keeps the button to retry', async () => {
    stub(async () => json(409, { title: 'Conflict', status: 409, detail: 'x', code: 'NO_OPEN_SESSION' }))
    const el = await render(STATE)
    await act(async () => button(el)!.click())
    expect(el.textContent).toContain('No citizen has a session at this point')
    expect(button(el)).toBeDefined()
  })

  it("redirects users who aren't a recycling point to /", async () => {
    stub(async () => json(201, {}), CITIZEN)
    const el = await render(STATE)
    expect(el.textContent).toBe('home')
  })
})
