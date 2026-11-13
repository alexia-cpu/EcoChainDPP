import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it } from 'vitest'
import { AuthProvider } from '../auth/AuthContext'
import { IdentifyPage } from './IdentifyPage'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
afterEach(() => container?.remove())

it('lets people pick an existing photo (no capture attribute forcing the camera)', async () => {
  container = document.createElement('div')
  document.body.append(container)
  await act(async () => createRoot(container).render(<AuthProvider><MemoryRouter><IdentifyPage /></MemoryRouter></AuthProvider>))
  const input = container.querySelector('input[type="file"]')!
  expect(input.getAttribute('accept')).toBe('image/*')
  expect(input.hasAttribute('capture')).toBe(false)
})
