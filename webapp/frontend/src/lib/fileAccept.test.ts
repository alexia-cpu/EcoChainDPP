import { describe, expect, it } from 'vitest'
import { credentialAcceptFor } from './fileAccept'

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15'
const WINDOWS = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'

describe('credentialAcceptFor', () => {
  it('filters to .jwt and .txt on desktop', () => {
    expect(credentialAcceptFor(WINDOWS, 'Win32', 0)).toBe('.jwt,.txt,application/vc+jwt,text/plain')
    expect(credentialAcceptFor(MAC, 'MacIntel', 0)).toBe('.jwt,.txt,application/vc+jwt,text/plain')
  })

  it('drops the filter on iPhone, where iOS would grey out .jwt files', () => {
    expect(credentialAcceptFor(IPHONE, 'iPhone', 5)).toBeUndefined()
  })

  it('drops the filter on an iPad that reports itself as a Mac', () => {
    expect(credentialAcceptFor(MAC, 'MacIntel', 5)).toBeUndefined()
  })
})
