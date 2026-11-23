import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { setTokens } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import { DashboardPage } from './DashboardPage'

// The map needs a real browser (Leaflet); it isn't what these tests look at.
vi.mock('../features/points/RecyclingPointsSection', () => ({ RecyclingPointsSection: () => 'points-map' }))

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const PUNT_VERD = '1b6f675f-765b-4971-b8d4-bc8fe279d84d'
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
let container: HTMLDivElement
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
  setTokens(null)
})

async function renderAs(user: object) {
  setTokens({ accessToken: 'a', refreshToken: 'r' })
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) =>
    String(input) === '/v1/users/me' ? json(user) : json({ items: [], nextCursor: null })))
  container = document.createElement('div')
  document.body.append(container)
  await act(async () => createRoot(container).render(<AuthProvider><MemoryRouter><DashboardPage /></MemoryRouter></AuthProvider>))
  return container
}

describe('DashboardPage', () => {
  it("shows a recycling point its own QR for citizens to scan", async () => {
    const el = await renderAs({ userId: 'p', email: 'puntverd@ecochain.local', displayName: 'PuntVerd', accountType: 'ENTITY', roles: ['RECYCLING_POINT'], entityId: PUNT_VERD })
    expect(el.textContent).toContain("Your point's QR")
    expect(el.textContent).toContain(PUNT_VERD)
  })

  it('does not show a point QR to citizens', async () => {
    const el = await renderAs({ userId: 'c', email: 'c@x', displayName: 'Calvo', accountType: 'CITIZEN', roles: ['CITIZEN'], entityId: null })
    expect(el.textContent).not.toContain("Your point's QR")
    expect(el.textContent).toContain('Start recycling')
  })

  const entity = (roles: string[]) => ({ userId: 'e', email: 'e@x', displayName: 'Empresa', accountType: 'ENTITY', roles, entityId: PUNT_VERD })

  it('shows the recycling points map only to citizens and admins', async () => {
    expect((await renderAs({ ...entity(['CITIZEN']), accountType: 'CITIZEN', entityId: null })).textContent).toContain('points-map')
    container.remove()
    expect((await renderAs({ ...entity(['ADMIN']), accountType: 'ADMIN', entityId: null })).textContent).toContain('points-map')
    container.remove()
    expect((await renderAs(entity(['RECYCLING_POINT']))).textContent).not.toContain('points-map')
    container.remove()
    expect((await renderAs(entity(['MANUFACTURER']))).textContent).not.toContain('points-map')
  })

  it('links manufacturers to the DPP registration, and nobody else', async () => {
    const el = await renderAs(entity(['MANUFACTURER']))
    expect(el.querySelector('a[href="/register-dpp"]')).not.toBeNull()
    expect(el.textContent).not.toContain('Recycling and rewards are available')
    container.remove()
    expect((await renderAs(entity(['LOGISTICS']))).querySelector('a[href="/register-dpp"]')).toBeNull()
  })

  it('greets each role with what it comes here to do', async () => {
    const cases: [string[], string][] = [
      [['CITIZEN'], 'What are you recycling today?'],
      [['RECYCLING_POINT'], 'Scan the items citizens bring in'],
      [['MANUFACTURER', 'LOGISTICS'], 'Register your products'],
      [['RETAILER'], 'reach your store'],
      [['LOGISTICS'], 'you ship and deliver'],
      [['ADMIN'], 'recycling points of the network'],
    ]
    for (const [roles, text] of cases) {
      expect((await renderAs(entity(roles))).textContent).toContain(text)
      container.remove()
    }
  })

  it('gives retailers, logistics and manufacturers the signed-event upload, not the citizen notice', async () => {
    for (const roles of [['RETAILER'], ['LOGISTICS'], ['MANUFACTURER']]) {
      const el = await renderAs(entity(roles))
      expect(el.querySelector('a[href="/update-status"]')).not.toBeNull()
      expect(el.textContent).not.toContain('Recycling and rewards are available')
      container.remove()
    }
    expect((await renderAs(entity(['RECYCLING_POINT']))).querySelector('a[href="/update-status"]')).toBeNull()
  })
})
