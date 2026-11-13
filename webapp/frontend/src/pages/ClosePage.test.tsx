import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setTokens } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import { DEMO_DPP } from '../features/dpp/fixtures'
import { ClosePage } from './ClosePage'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
const POINT_USER = { userId: 'p', email: 'p@x', displayName: 'Punt', accountType: 'ENTITY', roles: ['RECYCLING_POINT'], entityId: 'e' }
const classification = { materialCategory: 'plastic', confidence: 0.93, modelVersion: 'v1' }
const path = `/dpp/${DEMO_DPP.dppId}/close`

let container: HTMLDivElement
beforeEach(() => setTokens({ accessToken: 'acc', refreshToken: 'ref' }))
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
  setTokens(null)
})

function stub(onDeposit: (init: RequestInit) => Promise<Response>, dpp = DEMO_DPP) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url === '/v1/users/me') return json(200, POINT_USER)
    if (url === `/v1/dpp/${dpp.dppId}`) return json(200, dpp)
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
        <MemoryRouter initialEntries={[{ pathname: path, state }]}>
          <Routes><Route path="/dpp/:dppId/close" element={<ClosePage />} /></Routes>
        </MemoryRouter>
      </AuthProvider>,
    ),
  )
  return container
}

const button = (el: HTMLElement) =>
  [...el.querySelectorAll('button')].find((b) => /Mark as recycled|Registering/.test(b.textContent ?? '')) as HTMLButtonElement | undefined

describe('ClosePage', () => {
  it('asks for a new photo when there is no classification, and never registers a deposit', async () => {
    const fetchMock = stub(async () => json(201, {}))
    const el = await render(null)
    expect(el.textContent).toContain('Take the photo again')
    expect(el.querySelector('a[href="/identify"]')).not.toBeNull()
    expect(button(el)).toBeUndefined()
    expect(fetchMock.mock.calls.some(([u]) => String(u) === '/v1/recycling/deposits')).toBe(false)
  })

  it('reuses the Idempotency-Key when retrying, and disables the button while sending', async () => {
    const keys: (string | null)[] = []
    let release: (r: Response) => void = () => {}
    let call = 0
    stub((init) => {
      keys.push(new Headers(init.headers).get('Idempotency-Key'))
      call++
      if (call === 1) return Promise.reject(new TypeError('Failed to fetch'))
      return new Promise((resolve) => { release = resolve })
    })
    const el = await render({ classification })
    await act(async () => button(el)!.click())
    await act(async () => button(el)!.click())
    expect(button(el)!.disabled).toBe(true)
    await act(async () => release(json(201, { result: 'ACCEPTED' })))
    expect(keys).toHaveLength(2)
    expect(keys[0]).toBeTruthy()
    expect(keys[1]).toBe(keys[0])
    expect(el.textContent).toContain('Recycled. The citizen gets their ECO')
  })

  it('uses the Idempotency-Key created with the photo, so a reload cannot register a second deposit', async () => {
    let key: string | null = null
    stub(async (init) => {
      key = new Headers(init.headers).get('Idempotency-Key')
      return json(201, { result: 'REJECTED', reasons: ['LOW_CONFIDENCE'] })
    })
    const el = await render({ classification, idempotencyKey: 'key-from-identify' })
    await act(async () => button(el)!.click())
    expect(key).toBe('key-from-identify')
  })

  it('sends the productId of the DPP and the ML classification', async () => {
    let body: unknown
    stub(async (init) => {
      body = JSON.parse(String(init.body))
      return json(201, { result: 'ACCEPTED' })
    })
    const el = await render({ classification })
    await act(async () => button(el)!.click())
    expect(body).toEqual({ productId: DEMO_DPP.productId, classification })
  })

  it('after a rejection, offers a new photo instead of sending the same deposit again', async () => {
    stub(async () => json(201, { result: 'REJECTED', reasons: ['LOW_CONFIDENCE'] }))
    const el = await render({ classification, idempotencyKey: 'k' })
    await act(async () => button(el)!.click())
    expect(el.textContent).toContain('Not accepted')
    expect(button(el)).toBeUndefined()
    expect(el.textContent).toContain('Take the photo again')
    expect(el.querySelector('a[href="/identify"]')).not.toBeNull()
  })

  it('keeps the button after a session conflict, so staff can retry once the citizen scans', async () => {
    stub(async () => json(409, { title: 'Conflict', status: 409, detail: 'x', code: 'NO_OPEN_SESSION' }))
    const el = await render({ classification, idempotencyKey: 'k' })
    await act(async () => button(el)!.click())
    expect(el.textContent).toContain('No citizen has a session at this point')
    expect(button(el)).toBeDefined()
  })

  it('does not call a server error "no passport"', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) =>
      String(input) === '/v1/users/me' ? json(200, POINT_USER) : json(500, { title: 'Internal Server Error', status: 500 })))
    const el = await render({ classification })
    expect(el.textContent).toContain('The server had a problem loading this passport')
    expect(el.textContent).not.toContain('No passport')
  })

  it('says the item is already recycled', async () => {
    stub(async () => json(201, {}), { ...DEMO_DPP, status: 'RECYCLED' })
    const el = await render({ classification })
    expect(el.textContent).toContain('Already recycled')
    expect(button(el)).toBeUndefined()
  })
})
