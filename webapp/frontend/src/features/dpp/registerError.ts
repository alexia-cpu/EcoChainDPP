import { ApiError } from '../../api/client'

export interface RegisterFailure {
  message: string
  /** Extra lines from PT2's problem (`errors`), e.g. why the signature check failed. */
  details: string[]
}

/** Why PT2 refused a DPP credential: the problem's `detail`, plus its `errors` when it sends them. */
export function registerDppError(err: unknown): RegisterFailure {
  if (!(err instanceof ApiError)) {
    return { message: 'Could not reach the server. Check your connection and try again.', details: [] }
  }
  const errors = Array.isArray(err.problem.errors)
    ? err.problem.errors.filter((e): e is string => typeof e === 'string' && e !== err.message)
    : []
  return { message: err.message, details: errors }
}
