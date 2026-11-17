import QRCode from 'qrcode'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setTokens } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import { RoleRoute } from '../auth/RoleRoute'
import { DEMO_DPP } from '../features/dpp/fixtures'
import { RegisterDppPage } from './RegisterDppPage'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const json = (status: number, body: unknown, type = 'application/json') =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': type } })
const MAKER = { userId: 'm', email: 'm@x', displayName: 'Fabricante', accountType: 'ENTITY', roles: ['MANUFACTURER'], entityId: '0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5' }
const JWT = 'eyJhbGciOiJFUzI1NksiLCJ0eXAiOiJ2Yytqd3QifQ.eyJkZW1vIjp0cnVlfQ.c2lnbmF0dXJl'

let container: HTMLDivElement
beforeEach(() => setTokens({ accessToken: 'acc', refreshToken: 'ref' }))
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
  setTokens(null)
})

function stub(onPost: (init: RequestInit) => Response, me: object = MAKER) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url === '/v1/users/me') return json(200, me)
    if (url.startsWith('/v1/dpp?')) return json(200, { items: [DEMO_DPP], nextCursor: null })
    if (url === '/v1/dpp' && init?.method === 'POST') return onPost(init)
    throw new Error('unexpected ' + url)
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

async function render() {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () =>
    createRoot(container).render(
      <AuthProvider>
        <MemoryRouter initialEntries={['/register-dpp']}>
          <Routes>
            <Route path="/register-dpp" element={<RoleRoute role="MANUFACTURER"><RegisterDppPage /></RoleRoute>} />
            <Route path="/" element={<p>home</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    ),
  )
  return container
}

async function submit(el: HTMLElement, text: string) {
  const area = el.querySelector('textarea')!
  await act(async () => {
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(area), 'value')!.set!.call(area, text)
    area.dispatchEvent(new Event('input', { bubbles: true }))
  })
  await act(async () => el.querySelector('form')!.requestSubmit())
  await act(async () => {}) // let the QR render
}

describe('RegisterDppPage', () => {
  it('sends other roles back home', async () => {
    stub(() => json(500, {}), { ...MAKER, roles: ['RECYCLING_POINT'] })
    expect((await render()).textContent).toBe('home')
  })

  it("lists the manufacturer's DPPs", async () => {
    stub(() => json(500, {}))
    const el = await render()
    expect(el.textContent).toContain('Agua mineral 500 ml')
    expect(el.querySelector(`a[href="/dpp/${DEMO_DPP.dppId}"]`)).not.toBeNull()
  })

  it('posts the JWT as a raw vc+jwt body and shows the id, link and QR of the productId', async () => {
    let sent: RequestInit = {}
    stub((init) => { sent = init; return json(201, DEMO_DPP) })
    const el = await render()
    await submit(el, `${JWT}\n`)

    expect(sent.body).toBe(JWT)
    expect(new Headers(sent.headers).get('Content-Type')).toBe('application/vc+jwt')
    expect(el.textContent).toContain('DPP registered')
    expect(el.textContent).toContain(DEMO_DPP.dppId)
    const img = el.querySelector(`img[alt="QR code of ${DEMO_DPP.productId}"]`)!
    const svg = await QRCode.toString(DEMO_DPP.productId, { type: 'svg', margin: 1, errorCorrectionLevel: 'M' })
    expect(img.getAttribute('src')).toBe(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`)
  })

  it("shows the problem's detail and failed checks when PT2 refuses it", async () => {
    stub(() => json(400, { title: 'Credencial inválida', status: 400, detail: 'Comprobaciones fallidas: signatureValid', errors: ['Firma no válida'] }, 'application/problem+json'))
    const el = await render()
    await submit(el, JWT)
    const alert = el.querySelector('[role="alert"]')!
    expect(alert.textContent).toContain('Comprobaciones fallidas: signatureValid')
    expect(alert.textContent).toContain('Firma no válida')
    expect(el.textContent).not.toContain('DPP registered')
  })
})
