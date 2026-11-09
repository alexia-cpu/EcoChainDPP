import type { Deposit, RejectionReason } from '../api/endpoints'

const REASONS: Record<RejectionReason, string> = {
  SESSION_INVALID: 'The recycling session had expired',
  DPP_NOT_FOUND: 'No product passport found for this item',
  CREDENTIAL_INVALID: "The product passport couldn't be verified",
  MANUFACTURER_INACTIVE: 'The manufacturer is no longer active',
  ALREADY_RECYCLED: 'This item was already recycled',
  TYPE_MISMATCH: "Material didn't match the product passport",
  LOW_CONFIDENCE: "The item couldn't be identified clearly",
  NOT_RECYCLABLE: "This item isn't recyclable",
}

export function reasonLabel(reason: RejectionReason): string {
  return REASONS[reason] ?? reason
}

export function earnedTotals(deposits: Deposit[]): { confirmed: bigint; pending: bigint } {
  let confirmed = 0n
  let pending = 0n
  for (const d of deposits) {
    if (d.result !== 'ACCEPTED' || !d.reward?.amount || !/^\d+$/.test(d.reward.amount)) continue
    if (d.reward.status === 'CONFIRMED') confirmed += BigInt(d.reward.amount)
    else if (d.reward.status === 'PENDING') pending += BigInt(d.reward.amount)
  }
  return { confirmed, pending }
}
