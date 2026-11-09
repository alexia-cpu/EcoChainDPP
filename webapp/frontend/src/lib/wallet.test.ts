import { describe, expect, it } from 'vitest'
import { isEthAddress } from './wallet'

describe('isEthAddress', () => {
  it('accepts 0x followed by 40 hex characters in any case', () => {
    expect(isEthAddress('0xee371cd9eb2a3d0ce3a5599ba11d141388dcdabc')).toBe(true)
    expect(isEthAddress('0xEE371CD9EB2A3D0CE3A5599BA11D141388DCDABC')).toBe(true)
  })
  it('rejects wrong length, missing prefix or non-hex', () => {
    expect(isEthAddress('0xee371cd9eb2a3d0ce3a5599ba11d141388dcdab')).toBe(false)
    expect(isEthAddress('ee371cd9eb2a3d0ce3a5599ba11d141388dcdabc')).toBe(false)
    expect(isEthAddress('0xzz371cd9eb2a3d0ce3a5599ba11d141388dcdabc')).toBe(false)
    expect(isEthAddress(' 0xee371cd9eb2a3d0ce3a5599ba11d141388dcdabc')).toBe(false)
  })
})
