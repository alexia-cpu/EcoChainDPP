import { expect, it } from 'vitest'
import { ApiError } from '../../api/client'
import { eventError } from './eventError'

it('maps each status to its message and keeps the checks that failed as details', () => {
  const bad = eventError(new ApiError(400, 'Bad Request', 'DTE no válido', { errors: ['firma incorrecta', 'DTE no válido'] }))
  expect(bad).toEqual({ message: "This event file isn't valid for this product.", details: ['DTE no válido', 'firma incorrecta'] })
  expect(eventError(new ApiError(403, 'Forbidden', 'x')).message).toBe("Your account can't register this event.")
  expect(eventError(new ApiError(404, 'Not Found', 'El DPP no existe')).message).toBe('Product not found.')
  expect(eventError(new ApiError(409, 'Conflict', 'x')).message).toContain('already uploaded')
})

it('no details when PT2 only sent a title, and a network error says so', () => {
  expect(eventError(new ApiError(403, 'Forbidden', 'Forbidden')).details).toEqual([])
  expect(eventError(new TypeError('Failed to fetch')).message).toContain('Could not reach the server')
})
