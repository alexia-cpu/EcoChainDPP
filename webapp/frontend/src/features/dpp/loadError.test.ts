import { expect, it } from 'vitest'
import { ApiError } from '../../api/client'
import { dppLoadError } from './loadError'

it('tells apart a missing passport, a server problem and no connection', () => {
  expect(dppLoadError(new ApiError(404, 'Not Found', 'x'))).toBe('No passport with this id.')
  expect(dppLoadError(new ApiError(422, 'Validation error', 'x'))).toBe('No passport with this id.')
  expect(dppLoadError(new ApiError(500, 'Internal Server Error', 'x'))).toBe('The server had a problem loading this passport. Try again.')
  expect(dppLoadError(new ApiError(403, 'Forbidden', 'Not yours'))).toBe('Not yours')
  expect(dppLoadError(new TypeError('Failed to fetch'))).toBe('Could not reach the server. Check your connection and try again.')
})
