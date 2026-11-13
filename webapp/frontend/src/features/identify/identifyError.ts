import { ApiError } from '../../api/client'
import { PhotoError } from '../../lib/image'

/** What to tell the user when a photo couldn't be turned into a product passport. */
export function identifyErrorMessage(err: unknown): string {
  if (err instanceof PhotoError) return "Couldn't prepare the photo. Try again."
  if (!(err instanceof ApiError)) return 'Could not reach the server. Check your connection and try again.'
  if (err.status === 503) return "Product recognition isn't available yet."
  if (err.status === 413) return 'The photo is too large.'
  return err.message
}
