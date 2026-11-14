import { ApiError } from '../../api/client'

/** Why a passport couldn't be loaded, in words for the reader. */
export function dppLoadError(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server. Check your connection and try again.'
  // PT2 answers 422 for an id that isn't a UUID: for a reader that's the same as not found.
  if (err.status === 404 || err.status === 422) return 'No passport with this id.'
  if (err.status >= 500) return 'The server had a problem loading this passport. Try again.'
  return err.message
}
