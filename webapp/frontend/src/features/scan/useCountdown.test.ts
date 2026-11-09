import { describe, expect, it } from 'vitest'
import { formatCountdown } from './useCountdown'

describe('formatCountdown', () => {
  it('shows minutes and zero-padded seconds, rounding partial seconds up', () => {
    expect(formatCountdown(5 * 60_000)).toBe('5:00')
    expect(formatCountdown(65_000)).toBe('1:05')
    expect(formatCountdown(400)).toBe('0:01')
    expect(formatCountdown(0)).toBe('0:00')
  })
})
