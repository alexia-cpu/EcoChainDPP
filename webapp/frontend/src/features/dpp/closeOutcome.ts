import { ApiError } from '../../api/client'
import type { Deposit } from '../../api/endpoints'
import { reasonLabel } from '../../lib/deposits'

export interface CloseOutcome {
  tone: 'ok' | 'warn' | 'error'
  text: string
  reasons?: string[]
}

function isDeposit(v: unknown): v is Deposit {
  return typeof v === 'object' && v !== null && 'result' in v
}

/** What the recycling point sees after "Mark as recycled": PT2's deposit, or why it failed. */
export function closeOutcome(result: Deposit | unknown): CloseOutcome {
  if (isDeposit(result)) {
    if (result.result === 'ACCEPTED') return { tone: 'ok', text: 'Recycled. The citizen gets their ECO' }
    return { tone: 'warn', text: 'Not accepted', reasons: (result.reasons ?? []).map(reasonLabel) }
  }
  if (!(result instanceof ApiError)) {
    return { tone: 'error', text: 'Could not reach the server. Check your connection and try again.' }
  }
  if (result.status === 409 && result.problem.code === 'NO_OPEN_SESSION') {
    return { tone: 'error', text: "No citizen has a session at this point. Ask them to scan the point's QR first." }
  }
  if (result.status === 409 && result.problem.code === 'MULTIPLE_OPEN_SESSIONS') {
    return { tone: 'error', text: 'More than one citizen has a session open here. Wait until only one does.' }
  }
  if (result.status === 503) return { tone: 'error', text: "The platform can't sign right now. Try again." }
  return { tone: 'error', text: result.message }
}
