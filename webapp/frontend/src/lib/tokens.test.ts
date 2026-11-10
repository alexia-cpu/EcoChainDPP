import { describe, expect, it } from 'vitest'
import { formatTokenAmount } from './tokens'

describe('formatTokenAmount', () => {
  it('formats whole token amounts from 18-decimal minimal units', () => {
    expect(formatTokenAmount('65000000000000000000')).toBe('65')
  })
  it('keeps up to two decimals, truncating, with thousands separators', () => {
    expect(formatTokenAmount('125500000000000000000')).toBe('125.5')
    expect(formatTokenAmount('1234567890000000000000')).toBe('1,234.56')
  })
  it('shows tiny non-zero balances as <0.01', () => {
    expect(formatTokenAmount('1')).toBe('<0.01')
    expect(formatTokenAmount('0')).toBe('0')
  })
  it('shows a dash for a missing or malformed amount', () => {
    expect(formatTokenAmount(null)).toBe('—')
    expect(formatTokenAmount(undefined)).toBe('—')
    expect(formatTokenAmount('abc')).toBe('—')
  })
  it('supports other decimal counts', () => {
    expect(formatTokenAmount('1050', 2)).toBe('10.5')
  })
})
