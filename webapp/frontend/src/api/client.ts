// HTTP client for the EcoChain DPP API (api/openapi.yaml). Every path is relative to /v1.
export const API_BASE = '/v1'

const TOKENS_KEY = 'ecochain.tokens'
const AUTH_PATHS = new Set(['/auth/login', '/auth/register', '/auth/refresh'])

export interface Tokens {
  accessToken: string
  refreshToken: string
}

/** An RFC 9457 problem (or any non-2xx response) turned into an Error. */
export class ApiError extends Error {
  status: number
  title: string
  /** The whole problem body, with any extra fields (e.g. `sessionId`, `code`). */
  problem: Record<string, unknown>

  constructor(status: number, title: string, message: string, problem: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.title = title
    this.problem = problem
  }
}

let tokens: Tokens | null = readStoredTokens()
let refreshing: Promise<boolean> | null = null
let onUnauthorized: () => void = () => {}

function readStoredTokens(): Tokens | null {
  try {
    const raw = localStorage.getItem(TOKENS_KEY)
    return raw ? (JSON.parse(raw) as Tokens) : null
  } catch {
    return null
  }
}

export function setTokens(t: Tokens | null): void {
  tokens = t ? { accessToken: t.accessToken, refreshToken: t.refreshToken } : null
  try {
    if (tokens) localStorage.setItem(TOKENS_KEY, JSON.stringify(tokens))
    else localStorage.removeItem(TOKENS_KEY)
  } catch {
    // Storage unavailable (private mode); tokens still live in memory.
  }
}

export function getAccessToken(): string | null {
  return tokens?.accessToken ?? null
}

export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers)
  if (tokens && !AUTH_PATHS.has(path)) headers.set('Authorization', `Bearer ${tokens.accessToken}`)
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  return fetch(API_BASE + path, { ...init, headers })
}

// One refresh at a time: concurrent 401s all wait for the same attempt.
// Resolves false when the server rejects the refresh token (the session is over) and throws on
// network or server errors, so a dropped connection never logs the user out.
function refreshTokens(): Promise<boolean> {
  refreshing ??= (async () => {
    const refreshToken = tokens?.refreshToken
    if (!refreshToken) return false
    const res = await send('/auth/refresh', { method: 'POST', body: JSON.stringify({ refreshToken }) })
    if (res.status >= 500) throw await toError(res)
    if (!res.ok) return false
    setTokens((await res.json()) as Tokens)
    return true
  })().finally(() => {
    refreshing = null
  })
  return refreshing
}

// Gets a usable access token after `failed` was rejected. The contract revokes a refresh token
// once used, so first pick up tokens that another tab or an earlier request already renewed.
async function renewAccess(failed: string | undefined): Promise<boolean> {
  const stored = readStoredTokens()
  if (stored && stored.accessToken !== failed) {
    tokens = stored
    return true
  }
  if (tokens && tokens.accessToken !== failed) return true
  return refreshTokens()
}

async function toError(res: Response): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as { title?: string; detail?: string } | null
  const title = body?.title ?? `Request failed (${res.status})`
  return new ApiError(res.status, title, body?.detail ?? title, body ?? {})
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const sentWith = tokens?.accessToken
  let res = await send(path, init)

  if (res.status === 401 && !AUTH_PATHS.has(path)) {
    if (await renewAccess(sentWith)) {
      res = await send(path, init)
    }
    if (res.status === 401) {
      setTokens(null)
      onUnauthorized()
    }
  }

  if (!res.ok) throw await toError(res)
  if (res.status === 204) return undefined as T
  return (await res.json().catch(() => undefined)) as T
}
