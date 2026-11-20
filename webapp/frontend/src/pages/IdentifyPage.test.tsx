import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes, useParams } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setTokens } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import { RoleRoute } from '../auth/RoleRoute'
import { IdentifyPage } from './IdentifyPage'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

// Camera and QR reader need a real browser: the stand-in hands the page a decoded QR text.
const h = vi.hoisted(() => ({ onCode: (_text: string) => {} }))
vi.mock('../features/scan/useCamera', () => {
  const camera = { videoRef: { current: null }, status: 'live', error: null, start: async () => {}, stop: () => {}, grabFrame: () => null }
  return { useCamera: () => camera }
})
vi.mock('../features/scan/useQrScanner', () => ({
  useQrScanner: (_camera: unknown, _active: boolean, onCode: (text: string) => void) => { h.onCode = onCode },
}))

const DPP_ID = '6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12'
const user = (roles: string[]) => ({ userId: 'u', email: 'u@x', displayName: 'U', accountType: 'CITIZEN', roles })

let container: HTMLDivElement
beforeEach(() => setTokens({ accessToken: 'acc', refreshToken: 'ref' }))
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
  setTokens(null)
})

function Passport() {
  return <p id="passport">{useParams().dppId}</p>
}

async function render(roles: string[]) {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(user(roles)), { status: 200, headers: { 'content-type': 'application/json' } })))
  container = document.createElement('div')
  document.body.append(container)
  await act(async () =>
    createRoot(container).render(
      <AuthProvider>
        <MemoryRouter initialEntries={['/identify']}>
          <Routes>
            <Route path="/identify" element={<RoleRoute role={['CITIZEN', 'RECYCLING_POINT']}><IdentifyPage /></RoleRoute>} />
            <Route path="/dpp/:dppId" element={<Passport />} />
            <Route path="/" element={<p id="home">home</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    ),
  )
  return container
}

describe('IdentifyPage for citizens', () => {
  it("a package's QR opens its passport", async () => {
    const el = await render(['CITIZEN'])
    expect(el.textContent).toContain('Scan a package')
    await act(async () => h.onCode(`https://alana.shark-caiman.ts.net/dpp/${DPP_ID}`))
    expect(el.querySelector('#passport')?.textContent).toBe(DPP_ID)
  })

  it("a QR that isn't a passport shows an error and stays", async () => {
    const el = await render(['CITIZEN'])
    await act(async () => h.onCode('did:web:api.ecochain.local:v1:entities:731721ef-ec73-4ade-b48d-74f8afa4a6af'))
    expect(el.querySelector('[role="alert"]')?.textContent).toContain("isn't a product passport")
    expect(el.querySelector('#passport')).toBeNull()
  })

  it('other roles are sent home', async () => {
    const el = await render(['RETAILER'])
    expect(el.querySelector('#home')).not.toBeNull()
  })
})
