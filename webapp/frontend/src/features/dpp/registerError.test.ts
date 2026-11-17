import { describe, expect, it } from 'vitest'
import { ApiError } from '../../api/client'
import { registerDppError } from './registerError'

describe('registerDppError', () => {
  it('shows the problem detail and the failed checks PT2 lists', () => {
    const err = new ApiError(400, 'Credencial inválida', 'Comprobaciones fallidas: signatureValid',
      { detail: 'Comprobaciones fallidas: signatureValid', errors: ['Firma no válida'] })
    expect(registerDppError(err)).toEqual({ message: 'Comprobaciones fallidas: signatureValid', details: ['Firma no válida'] })
  })

  it('does not repeat an error that is already the detail', () => {
    const err = new ApiError(400, 'Credencial inválida', 'El cuerpo no es un JWS compacto',
      { errors: ['El cuerpo no es un JWS compacto'] })
    expect(registerDppError(err).details).toEqual([])
  })

  it('uses the detail of a conflict or a forbidden answer', () => {
    expect(registerDppError(new ApiError(409, 'Conflict', 'Ya existe un DPP para ese envase')).message)
      .toBe('Ya existe un DPP para ese envase')
  })

  it('explains a network failure', () => {
    expect(registerDppError(new TypeError('fetch failed')).message).toMatch(/reach the server/)
  })
})
