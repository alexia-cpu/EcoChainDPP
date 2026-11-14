import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, setTokens } from './client'
import { createDeposit, getDpp, identifyProduct } from './endpoints'

function stubFetch(body: unknown, status = 200) {
  const fn = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
    new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } }))
  vi.stubGlobal('fetch', fn)
  return fn
}

describe('endpoints', () => {
  beforeEach(() => setTokens(null))
  afterEach(() => vi.unstubAllGlobals())

  it('sends the photo to ML as multipart field "image"', async () => {
    const result = { dppId: 'd1', classification: { materialCategory: 'plastic', confidence: 0.9, modelVersion: 'v1' } }
    const fetchMock = stubFetch(result)
    await expect(identifyProduct(new Blob(['x'], { type: 'image/jpeg' }))).resolves.toEqual(result)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/v1/ml/identify')
    expect(init?.method).toBe('POST')
    expect(init?.body).toBeInstanceOf(FormData)
    expect((init!.body as FormData).get('image')).toBeInstanceOf(Blob)
  })

  it('rejects an ML answer without a product', async () => {
    stubFetch({})
    const err = (await identifyProduct(new Blob(['x'])).catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(502)
    expect(err.message).toBe('ML returned no product')
  })

  it('keeps only the three classification fields PT2 accepts', async () => {
    stubFetch({ dppId: 'd1', classification: { materialCategory: 'plastic', confidence: 0.9, modelVersion: 'v1', top5: [], label: 'x' }, extra: 1 })
    await expect(identifyProduct(new Blob(['x']))).resolves.toEqual({
      dppId: 'd1', classification: { materialCategory: 'plastic', confidence: 0.9, modelVersion: 'v1' },
    })
  })

  it('rejects a classification with the wrong types', async () => {
    for (const classification of [
      { materialCategory: 'plastic', confidence: '0.9', modelVersion: 'v1' },
      { materialCategory: 7, confidence: 0.9, modelVersion: 'v1' },
      { materialCategory: 'plastic', confidence: 0.9 },
    ]) {
      stubFetch({ dppId: 'd1', classification })
      const err = (await identifyProduct(new Blob(['x'])).catch((e: unknown) => e)) as ApiError
      expect(err).toBeInstanceOf(ApiError)
      expect(err.status).toBe(502)
    }
  })

  it('sends the Idempotency-Key with a deposit', async () => {
    const fetchMock = stubFetch({}, 201)
    await createDeposit({ productId: 'https://x', classification: { materialCategory: 'plastic', confidence: 0.9, modelVersion: 'v1' } }, 'k1')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/v1/recycling/deposits')
    expect(new Headers(init?.headers).get('Idempotency-Key')).toBe('k1')
  })

  it('asks for the DPP as JSON', async () => {
    const fetchMock = stubFetch({})
    await getDpp('id')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/v1/dpp/id')
    expect(new Headers(init?.headers).get('Accept')).toBe('application/json')
  })
})
