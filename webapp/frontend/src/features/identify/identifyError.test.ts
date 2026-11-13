import { expect, it } from 'vitest'
import { ApiError } from '../../api/client'
import { PhotoError } from '../../lib/image'
import { identifyErrorMessage } from './identifyError'

it('explains each way identifying a product can fail', () => {
  expect(identifyErrorMessage(new ApiError(503, 'Service Unavailable', 'ML not available'))).toBe("Product recognition isn't available yet.")
  expect(identifyErrorMessage(new ApiError(413, 'Request Entity Too Large', 'x'))).toBe('The photo is too large.')
  expect(identifyErrorMessage(new ApiError(422, 'Unprocessable', 'No valid product in the photo'))).toBe('No valid product in the photo')
  expect(identifyErrorMessage(new TypeError('Failed to fetch'))).toBe('Could not reach the server. Check your connection and try again.')
})

it('does not blame the connection when the photo itself could not be prepared', () => {
  expect(identifyErrorMessage(new PhotoError())).toBe("Couldn't prepare the photo. Try again.")
})
