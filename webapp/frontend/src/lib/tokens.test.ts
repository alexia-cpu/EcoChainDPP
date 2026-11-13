import { describe, expect, it } from 'vitest'
import { formatTokenAmount } from './tokens'

describe('formatTokenAmount', () => {
  it('shows ECO as whole tokens (PT5: 0 decimals)', () => {
    expect(formatTokenAmount('10')).toBe('10')
    expect(formatTokenAmount('0')).toBe('0')
  })
  it('adds thousands separators', () => {
    expect(formatTokenAmount('1234567')).toBe('1,234,567')
  })
  it('shows a dash for a missing or malformed amount', () => {
    expect(formatTokenAmount(null)).toBe('—')
    expect(formatTokenAmount(undefined)).toBe('—')
    expect(formatTokenAmount('abc')).toBe('—')
  })
  it('supports tokens with decimals, truncating to two and showing tiny amounts as <0.01', () => {
    expect(formatTokenAmount('65000000000000000000', 18)).toBe('65')
    expect(formatTokenAmount('1234567890000000000000', 18)).toBe('1,234.56')
    expect(formatTokenAmount('1', 18)).toBe('<0.01')
    expect(formatTokenAmount('1050', 2)).toBe('10.5')
  })
})
