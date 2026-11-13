import { describe, expect, it } from 'vitest'
import { ApiError } from '../../api/client'
import type { Deposit } from '../../api/endpoints'
import { closeOutcome } from './closeOutcome'

const deposit = (d: Partial<Deposit>) => d as Deposit
const conflict = (code: string) => new ApiError(409, 'Conflict', 'x', { code })

describe('closeOutcome', () => {
  it('confirms an accepted deposit', () => {
    expect(closeOutcome(deposit({ result: 'ACCEPTED' }))).toEqual({ tone: 'ok', text: 'Recycled. The citizen gets their ECO' })
  })

  it('lists the reasons of a rejected deposit', () => {
    expect(closeOutcome(deposit({ result: 'REJECTED', reasons: ['TYPE_MISMATCH'] }))).toEqual({
      tone: 'warn', text: 'Not accepted', reasons: ["Material didn't match the product passport"],
    })
  })

  it('explains each session conflict', () => {
    expect(closeOutcome(conflict('NO_OPEN_SESSION')).text).toBe(
      "No citizen has a session at this point. Ask them to scan the point's QR first.")
    expect(closeOutcome(conflict('MULTIPLE_OPEN_SESSIONS')).text).toBe(
      'More than one citizen has a session open here. Wait until only one does.')
  })

  it('asks to retry when the platform cannot sign', () => {
    expect(closeOutcome(new ApiError(503, 'Service Unavailable', 'x'))).toEqual({ tone: 'error', text: "The platform can't sign right now. Try again." })
  })

  it('shows any other API error as it comes', () => {
    expect(closeOutcome(new ApiError(403, 'Forbidden', 'Tu entidad no puede registrar depósitos'))).toEqual({ tone: 'error', text: 'Tu entidad no puede registrar depósitos' })
  })
})
