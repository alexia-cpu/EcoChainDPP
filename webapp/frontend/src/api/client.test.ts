import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getAccessToken, request, setTokens, setUnauthorizedHandler } from './client'

type Handler = (url: string, init: RequestInit) => Response | Promise<Response>

function json(status: number, body?: unknown, type = 'application/json') {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'content-type': type },
  })
}

function stubFetch(handler: Handler) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => handler(String(input), init ?? {}))
  vi.stubGlobal('fetch', fn)
  return fn
}

const bearer = (init: RequestInit) => new Headers(init.headers).get('Authorization')

describe('request', () => {
  beforeEach(() => {
    setTokens(null)
    setUnauthorizedHandler(() => {})
  })
  afterEach(() => vi.unstubAllGlobals())

  it('calls the API under /v1 with the access token', async () => {
    const fetchMock = stubFetch(() => json(200, { ok: true }))
    setTokens({ accessToken: 'acc', refreshToken: 'ref' })
    await request('/users/me')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/v1/users/me')
    expect(bearer(init!)).toBe('Bearer acc')
  })

  it('uses the problem detail as the error message', async () => {
    stubFetch(() => json(409, { title: 'Conflict', status: 409, detail: 'Email already registered' }, 'application/problem+json'))
    const err = (await request('/auth/register', { method: 'POST' }).catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(409)
    expect(err.message).toBe('Email already registered')
  })

  it('falls back to the problem title, then to a generic message', async () => {
    stubFetch(() => json(422, { title: 'Validation error' }, 'application/problem+json'))
    await expect(request('/users/me', { method: 'PATCH' })).rejects.toThrow('Validation error')
    stubFetch(() => new Response(null, { status: 415 }))
    await expect(request('/users/me', { method: 'PATCH' })).rejects.toThrow('Request failed (415)')
  })

  it('refreshes once on 401 and retries with the new access token', async () => {
    setTokens({ accessToken: 'old', refreshToken: 'ref' })
    const fetchMock = stubFetch((url, init) => {
      if (url === '/v1/auth/refresh') return json(200, { accessToken: 'new', refreshToken: 'ref2', expiresIn: 900, tokenType: 'Bearer' })
      return bearer(init) === 'Bearer new' ? json(200, { ok: true }) : json(401, { title: 'Unauthorized' })
    })
    await expect(request('/users/me')).resolves.toEqual({ ok: true })
    expect(getAccessToken()).toBe('new')
    const refreshCall = fetchMock.mock.calls.find(([u]) => u === '/v1/auth/refresh')!
    expect(JSON.parse(String(refreshCall[1]!.body))).toEqual({ refreshToken: 'ref' })
  })

  it('shares one refresh between concurrent 401s', async () => {
    setTokens({ accessToken: 'old', refreshToken: 'ref' })
    const fetchMock = stubFetch((url, init) => {
      if (url === '/v1/auth/refresh') return json(200, { accessToken: 'new', refreshToken: 'ref2', expiresIn: 900, tokenType: 'Bearer' })
      return bearer(init) === 'Bearer new' ? json(200, {}) : json(401, {})
    })
    await Promise.all([request('/users/me'), request('/users/me/deposits')])
    expect(fetchMock.mock.calls.filter(([u]) => u === '/v1/auth/refresh')).toHaveLength(1)
  })

  it('clears tokens and calls the unauthorized handler when refresh fails', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    setTokens({ accessToken: 'old', refreshToken: 'ref' })
    stubFetch(() => json(401, { title: 'Unauthorized' }))
    await expect(request('/users/me')).rejects.toMatchObject({ status: 401 })
    expect(handler).toHaveBeenCalledTimes(1)
    expect(getAccessToken()).toBeNull()
  })

  it('adopts tokens another tab already refreshed instead of reusing a revoked refresh token', async () => {
    setTokens({ accessToken: 'old', refreshToken: 'R1' })
    // Another tab rotated R1 -> R2 and stored the new pair.
    localStorage.setItem('ecochain.tokens', JSON.stringify({ accessToken: 'new', refreshToken: 'R2' }))
    const fetchMock = stubFetch((url, init) => {
      if (url === '/v1/auth/refresh') return json(401, { title: 'Unauthorized' })
      return bearer(init) === 'Bearer new' ? json(200, { ok: true }) : json(401, {})
    })
    await expect(request('/users/me')).resolves.toEqual({ ok: true })
    expect(fetchMock.mock.calls.some(([u]) => u === '/v1/auth/refresh')).toBe(false)
    expect(getAccessToken()).toBe('new')
  })

  it('keeps the session when the refresh fails because of the network', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    setTokens({ accessToken: 'old', refreshToken: 'ref' })
    stubFetch((url) => {
      if (url === '/v1/auth/refresh') throw new TypeError('Failed to fetch')
      return json(401, {})
    })
    await expect(request('/users/me')).rejects.toThrow('Failed to fetch')
    expect(getAccessToken()).toBe('old')
    expect(handler).not.toHaveBeenCalled()
  })

  it('does not refresh or log out on a failed login', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    const fetchMock = stubFetch(() => json(401, { title: 'Unauthorized', detail: 'Wrong email or password' }))
    await expect(request('/auth/login', { method: 'POST' })).rejects.toThrow('Wrong email or password')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(handler).not.toHaveBeenCalled()
  })

  it('keeps the extra fields of a problem', async () => {
    stubFetch(() => json(409, { title: 'Conflict', status: 409, detail: 'Open session', sessionId: 'abc' }, 'application/problem+json'))
    const err = (await request('/recycling/sessions', { method: 'POST' }).catch((e: unknown) => e)) as ApiError
    expect(err.problem.sessionId).toBe('abc')
  })

  it('returns undefined on 204', async () => {
    stubFetch(() => new Response(null, { status: 204 }))
    await expect(request('/recycling/sessions/x', { method: 'DELETE' })).resolves.toBeUndefined()
  })
})
