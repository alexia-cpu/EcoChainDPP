import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import { getAccessToken, setTokens } from '../api/client'
import { AuthProvider } from './AuthContext'

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true

afterEach(() => vi.unstubAllGlobals())

it('keeps the saved session when the API cannot be reached at startup', async () => {
  setTokens({ accessToken: 'acc', refreshToken: 'ref' })
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
  const root = createRoot(document.createElement('div'))
  await act(async () => {
    root.render(<AuthProvider><span /></AuthProvider>)
  })
  expect(getAccessToken()).toBe('acc')
  act(() => root.unmount())
})
