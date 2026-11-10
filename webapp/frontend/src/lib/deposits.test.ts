import { describe, expect, it } from 'vitest'
import type { Deposit } from '../api/endpoints'
import { earnedTotals, reasonLabel } from './deposits'

const dep = (result: Deposit['result'], reward: Deposit['reward']): Deposit => ({
  depositId: 'd', productId: 'https://id.ecochain.local/dpp/x', citizenId: 'c', pointId: 'p',
  result, reasons: [], reward, createdAt: '2026-10-25T18:42:00Z',
})

describe('earnedTotals', () => {
  it('sums confirmed and pending rewards of accepted deposits separately', () => {
    const totals = earnedTotals([
      dep('ACCEPTED', { status: 'CONFIRMED', amount: '12000000000000000000', txHash: '0x1' }),
      dep('ACCEPTED', { status: 'CONFIRMED', amount: '8000000000000000000', txHash: '0x2' }),
      dep('ACCEPTED', { status: 'PENDING', amount: '10000000000000000000', txHash: null }),
      dep('ACCEPTED', { status: 'FAILED', amount: '5000000000000000000', txHash: null }),
      dep('REJECTED', null),
    ])
    expect(totals.confirmed).toBe(20000000000000000000n)
    expect(totals.pending).toBe(10000000000000000000n)
  })
})

describe('reasonLabel', () => {
  it('explains rejection reasons in plain English', () => {
    expect(reasonLabel('TYPE_MISMATCH')).toBe("Material didn't match the product passport")
    expect(reasonLabel('ALREADY_RECYCLED')).toBe('This item was already recycled')
  })
})
