import { ApiError } from '../../api/client'

export interface EventFailure {
  message: string
  /** PT2's own text (`detail` and `errors`): Spanish and technical, so only behind "Show details". */
  details: string[]
}

const MESSAGES: Record<number, string> = {
  400: "This event file isn't valid for this product.",
  403: "Your account can't register this event.",
  404: 'Product not found.',
  409: "This product isn't in the right state for this action, or this event was already uploaded.",
}

/** Why PT2 refused a lifecycle event (DTE), in the app's words. */
export function eventError(err: unknown): EventFailure {
  if (!(err instanceof ApiError)) {
    return { message: 'Could not reach the server. Check your connection and try again.', details: [] }
  }
  const errors = Array.isArray(err.problem.errors)
    ? err.problem.errors.filter((e): e is string => typeof e === 'string')
    : []
  const details = [...new Set([err.message, ...errors])].filter((d) => d && d !== err.title)
  return { message: MESSAGES[err.status] ?? err.message, details }
}
