import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'
import type { DppRecord, User } from '../../api/endpoints'
import { DppView } from './DppView'
import { DEMO_DPP } from './fixtures'
import { RecyclePanel } from './RecyclePanel'
import { formatDateTime } from '../../lib/format'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
afterEach(() => container?.remove())

async function render(ui: React.ReactNode): Promise<HTMLDivElement> {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () => createRoot(container).render(<MemoryRouter>{ui}</MemoryRouter>))
  return container
}

const citizen = { userId: 'u', email: 'c@x', displayName: 'C', accountType: 'CITIZEN', roles: ['CITIZEN'], entityId: null } as unknown as User

describe('DppView', () => {
  it('shows the product, the container and the materials', async () => {
    const text = (await render(<DppView dpp={DEMO_DPP} events={null} />)).textContent!
    expect(text).toContain('Agua mineral 500 ml')
    expect(text).toContain('Yellow bin (plastics and cans)')
    expect(text).toContain('Polietileno tereftalato')
    expect(text).toContain('90 %')
  })

  it('keeps raw JSON out of the main view', async () => {
    const el = await render(<DppView dpp={DEMO_DPP} events={null} />)
    const clone = el.cloneNode(true) as HTMLElement
    clone.querySelectorAll('details').forEach((d) => d.remove())
    expect(clone.textContent).not.toContain('{"')
  })

  it('lists every leaf by path in All data, without the JWT', async () => {
    const details = (await render(<DppView dpp={DEMO_DPP} events={null} />)).querySelector('details')!
    expect(details.textContent).toContain('credentialSubject.packaging.materialUsed[0].name')
    expect(details.textContent).not.toContain(DEMO_DPP.credential)
  })

  it('renders a DPP without optional parts', async () => {
    const decoded = structuredClone(DEMO_DPP.decoded) as unknown as { credentialSubject: Record<string, unknown> & { packaging: Record<string, unknown> } }
    delete decoded.credentialSubject.performanceClaim
    delete decoded.credentialSubject.packaging.materialUsed
    const dpp = { ...DEMO_DPP, anchorTxHash: null, decoded } as unknown as DppRecord
    const text = (await render(<DppView dpp={dpp} events={null} />)).textContent!
    expect(text).toContain('Pending')
    expect(text).not.toContain('Carbon footprint')
    expect(text).not.toMatch(/undefined|null|NaN/)
  })

  it('leaves no stray commas or empty links when names are missing', async () => {
    const decoded = structuredClone(DEMO_DPP.decoded) as unknown as { credentialSubject: Record<string, any> }
    const subject = decoded.credentialSubject
    subject.productCategory = [{ code: '2441' }, { code: '9999' }]
    const claim = subject.performanceClaim[0]
    subject.performanceClaim = [{ ...claim, id: undefined }, { ...claim, id: undefined, name: 'Second claim' }]
    subject.performanceClaim[0].referenceCriteria = [{ ...claim.referenceCriteria[0], name: undefined }]
    const el = await render(<DppView dpp={{ ...DEMO_DPP, decoded } as unknown as DppRecord} events={null} />)
    const product = [...el.querySelectorAll('section')].find((s) => s.querySelector('h2')?.textContent === 'Product')!
    expect(product.textContent).not.toContain('Category')
    expect(el.textContent).toContain('Second claim')
    const link = el.querySelector('a[href="https://www.iso.org/standard/71206.html"]')!
    expect(link.textContent).toBe('https://www.iso.org/standard/71206.html')
  })

  it('only links standards with an http(s) address', async () => {
    const decoded = structuredClone(DEMO_DPP.decoded) as unknown as { credentialSubject: Record<string, any> }
    const claim = decoded.credentialSubject.performanceClaim[0]
    decoded.credentialSubject.performanceClaim = [
      { ...claim, id: 'c1', referenceCriteria: [{ ...claim.referenceCriteria[0], id: 'javascript:alert(1)', name: 'Bad standard' }] },
      claim,
    ]
    const el = await render(<DppView dpp={{ ...DEMO_DPP, decoded } as unknown as DppRecord} events={null} />)
    expect(el.textContent).toContain('Bad standard')
    expect([...el.querySelectorAll('a')].some((a) => a.getAttribute('href')?.startsWith('javascript'))).toBe(false)
    expect(el.querySelector('a[href="https://www.iso.org/standard/71206.html"]')).not.toBeNull()
  })

  it('shows the journey from the events', async () => {
    const events = [
      { eventId: 'e1', dppId: DEMO_DPP.dppId, newStatus: 'MANUFACTURED', recordedAt: '2026-10-10T08:00:00Z' },
      { eventId: 'e2', dppId: DEMO_DPP.dppId, previousStatus: 'MANUFACTURED', newStatus: 'SOLD', recordedAt: '2026-10-12T08:00:00Z' },
    ] as unknown as Parameters<typeof DppView>[0]['events']
    const text = (await render(<DppView dpp={DEMO_DPP} events={events} />)).textContent!
    expect(text).toContain('Journey')
    expect(text).toContain('Manufactured')
  })

  it("dates each step by the signed event's time, not by when it was uploaded", async () => {
    const events = [
      { eventId: 'e1', dppId: DEMO_DPP.dppId, newStatus: 'IN_TRANSIT', recordedAt: '2026-11-20T16:23:00Z',
        epcisEvent: { eventTime: '2026-11-20T14:00:00+01:00' } },
    ] as unknown as Parameters<typeof DppView>[0]['events']
    const text = (await render(<DppView dpp={DEMO_DPP} events={events} />)).textContent!
    expect(text).toContain(formatDateTime('2026-11-20T14:00:00+01:00'))
    expect(text).not.toContain(formatDateTime('2026-11-20T16:23:00Z'))
  })
})

describe('RecyclePanel', () => {
  it('tells a citizen the container and links to the point scan', async () => {
    const el = await render(<RecyclePanel dpp={DEMO_DPP} user={citizen} />)
    await act(async () => el.querySelector('button')!.click())
    expect(el.textContent).toContain('Vaciar y depositar con el tapón puesto.')
    expect(el.querySelector('a[href="/scan"]')).not.toBeNull()
  })

  it('does not send non-citizen accounts to open a recycling session', async () => {
    const point = { ...citizen, accountType: 'ENTITY', roles: ['RECYCLING_POINT'] } as unknown as User
    const el = await render(<RecyclePanel dpp={DEMO_DPP} user={point} />)
    await act(async () => el.querySelector('button')!.click())
    expect(el.querySelector('a[href="/scan"]')).toBeNull()
    expect(el.textContent).toContain('ECO rewards are for citizen accounts.')
  })

  it('asks a visitor to sign in to earn ECO', async () => {
    const el = await render(<RecyclePanel dpp={DEMO_DPP} user={null} />)
    await act(async () => el.querySelector('button')!.click())
    expect(el.querySelector('a[href="/login"]')).not.toBeNull()
  })

  it('renders nothing once recycled', async () => {
    const el = await render(<RecyclePanel dpp={{ ...DEMO_DPP, status: 'RECYCLED' }} user={citizen} />)
    expect(el.textContent).toBe('')
  })
})
