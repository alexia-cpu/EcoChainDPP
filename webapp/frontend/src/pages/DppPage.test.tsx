import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { Link, MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setTokens } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import { DEMO_DPP } from '../features/dpp/fixtures'
import { DppPage } from './DppPage'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

let container: HTMLDivElement
beforeEach(() => setTokens(null))
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
})

async function renderAt(path: string) {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () =>
    createRoot(container).render(
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes><Route path="/dpp/:dppId" element={<DppPage />} /></Routes>
        </MemoryRouter>
      </AuthProvider>,
    ),
  )
  return container
}

describe('DppPage', () => {
  it('loads the DPP and its events in parallel, without a login', async () => {
    const pending: Record<string, (r: Response) => void> = {}
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => new Promise<Response>((resolve) => { pending[String(input)] = resolve })))
    const el = await renderAt(`/dpp/${DEMO_DPP.dppId}`)
    expect(Object.keys(pending).sort()).toEqual([`/v1/dpp/${DEMO_DPP.dppId}`, `/v1/dpp/${DEMO_DPP.dppId}/events`])
    await act(async () => {
      pending[`/v1/dpp/${DEMO_DPP.dppId}`](json(200, DEMO_DPP))
      pending[`/v1/dpp/${DEMO_DPP.dppId}/events`](json(200, []))
    })
    expect(el.textContent).toContain('Agua mineral 500 ml')
  })

  it('still shows the DPP when the events fail', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) =>
      String(input).endsWith('/events') ? json(500, { title: 'Internal Server Error' }) : json(200, DEMO_DPP)))
    const el = await renderAt(`/dpp/${DEMO_DPP.dppId}`)
    expect(el.textContent).toContain('Agua mineral 500 ml')
    expect(el.textContent).not.toContain('Journey')
  })

  it('shows "loading" instead of the previous passport when the id changes', async () => {
    const other = '11111111-2222-4333-8444-555555555555'
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) =>
      String(input).includes(other) ? new Promise<Response>(() => {}) : Promise.resolve(
        String(input).endsWith('/events') ? json(200, []) : json(200, DEMO_DPP))))
    container = document.createElement('div')
    document.body.append(container)
    await act(async () =>
      createRoot(container).render(
        <AuthProvider>
          <MemoryRouter initialEntries={[`/dpp/${DEMO_DPP.dppId}`]}>
            <Link to={`/dpp/${other}`}>next</Link>
            <Routes><Route path="/dpp/:dppId" element={<DppPage />} /></Routes>
          </MemoryRouter>
        </AuthProvider>,
      ),
    )
    expect(container.textContent).toContain('Agua mineral 500 ml')
    await act(async () => container.querySelector('a')!.click())
    expect(container.textContent).toContain('Loading passport')
    expect(container.textContent).not.toContain('Agua mineral 500 ml')
  })

  it('says there is no passport for an unknown or invalid id', async () => {
    for (const status of [404, 422]) {
      vi.stubGlobal('fetch', vi.fn(async () => json(status, { title: 'Not Found', status })))
      const el = await renderAt('/dpp/nope')
      expect(el.textContent).toContain('No passport with this id')
      el.remove()
    }
  })
})
