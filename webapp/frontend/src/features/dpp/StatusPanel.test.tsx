import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { DppRecord, LifecycleStatus, User } from '../../api/endpoints'
import { DEMO_DPP } from './fixtures'
import { nextStep } from './nextStep'
import { StatusPanel } from './StatusPanel'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

const dpp = (status: LifecycleStatus) => ({ ...DEMO_DPP, status }) as DppRecord
const user = (...roles: User['roles']) => ({ userId: 'u', email: 'u@x', displayName: 'U', accountType: 'ENTITY', roles }) as User
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

let container: HTMLDivElement
afterEach(() => {
  container?.remove()
  vi.unstubAllGlobals()
})

describe('nextStep', () => {
  it('the manufacturer or logistics ships a manufactured item', () => {
    expect(nextStep(dpp('MANUFACTURED'), user('MANUFACTURER', 'LOGISTICS'))?.label).toBe('Ship to store')
    expect(nextStep(dpp('MANUFACTURED'), user('LOGISTICS'))?.label).toBe('Ship to store')
  })
  it('the store receives and sells', () => {
    expect(nextStep(dpp('IN_TRANSIT'), user('RETAILER'))?.label).toBe('Mark as received')
    expect(nextStep(dpp('IN_STORE'), user('RETAILER'))?.label).toBe('Mark as sold')
  })
  it('nothing for the wrong role, a final status or no user', () => {
    expect(nextStep(dpp('MANUFACTURED'), user('RETAILER'))).toBeNull()
    expect(nextStep(dpp('IN_TRANSIT'), user('MANUFACTURER', 'LOGISTICS'))).toBeNull()
    expect(nextStep(dpp('SOLD'), user('RETAILER'))).toBeNull()
    expect(nextStep(dpp('IN_STORE'), user('CITIZEN'))).toBeNull()
    expect(nextStep(dpp('IN_STORE'), null)).toBeNull()
  })
})

async function render(onChanged = () => {}) {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () =>
    createRoot(container).render(<StatusPanel dpp={dpp('IN_TRANSIT')} user={user('RETAILER')} onChanged={onChanged} />))
  return container
}

async function pick(el: HTMLElement, text: string) {
  const input = el.querySelector('input[type="file"]') as HTMLInputElement
  Object.defineProperty(input, 'files', { value: [new File([text], 'received.vc.jwt')], configurable: true })
  await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
}

describe('StatusPanel', () => {
  it('posts the chosen file as a raw vc+jwt to the DPP events and reloads', async () => {
    const fetch = vi.fn(async () => json(201, { eventId: 'e' }))
    vi.stubGlobal('fetch', fetch)
    const onChanged = vi.fn()
    const el = await render(onChanged)
    expect(el.textContent).toContain('Mark as received')
    await pick(el, 'a.b.c\n')
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe(`/v1/dpp/${DEMO_DPP.dppId}/events`)
    expect(init.method).toBe('POST')
    expect(init.body).toBe('a.b.c')
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/vc+jwt')
    expect(onChanged).toHaveBeenCalledOnce()
  })

  it("explains a refusal in the app's words, with PT2's detail behind Show details", async () => {
    const detail = 'Un DPP en estado IN_STORE no admite el evento RECEIVED'
    vi.stubGlobal('fetch', vi.fn(async () => json(409, { title: 'Conflict', detail })))
    const onChanged = vi.fn()
    const el = await render(onChanged)
    await pick(el, 'a.b.c')
    const alert = el.querySelector('[role="alert"]')!
    expect(alert.querySelector('p')?.textContent).toBe("This product isn't in the right state for this action, or this event was already uploaded.")
    expect(alert.querySelector('details')?.textContent).toContain(detail)
    expect(onChanged).not.toHaveBeenCalled()
  })
})
