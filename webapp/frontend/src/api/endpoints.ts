import { ApiError, request, setTokens, type Tokens } from './client'
import type { components } from './schema'

type Schemas = components['schemas']
export type User = Schemas['User']
export type Deposit = Schemas['Deposit']
export type RejectionReason = Schemas['RejectionReason']
export type MaterialCategory = Schemas['MaterialCategory']
export type RecyclingSession = Schemas['RecyclingSession']
export type Entity = Schemas['Entity']
export type TokenPair = Schemas['TokenPair']
export type DppRecord = Schemas['DPPRecord']
export type DppEvent = Schemas['LifecycleEvent']
export type DepositCreate = Schemas['DepositCreate']
export type LifecycleStatus = Schemas['LifecycleStatus']
export type WasteStream = Schemas['WasteStream']
export type Classification = Schemas['MLClassification']

/** What the ML service answers for a photo (not in PT2's contract: see the bridge README). */
export interface IdentifyResult {
  dppId: string
  classification: Classification
}

export interface DepositPage {
  items: Deposit[]
  nextCursor?: string | null
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) })

export async function login(email: string, password: string): Promise<void> {
  const pair = await request<TokenPair>('/auth/login', json('POST', { email, password }))
  setTokens(pair as Tokens)
}

export const register = (body: Schemas['RegisterRequest']) =>
  request<User>('/auth/register', json('POST', body))

export const getMe = () => request<User>('/users/me')

export const updateMe = (body: { displayName?: string; walletAddress?: string }) =>
  request<User>('/users/me', json('PATCH', body))

export function listMyDeposits(cursor?: string | null, limit = 20) {
  const q = new URLSearchParams({ limit: String(limit) })
  if (cursor) q.set('cursor', cursor)
  return request<DepositPage>(`/users/me/deposits?${q}`)
}

export const openRecyclingSession = (pointId: string) =>
  request<RecyclingSession>('/recycling/sessions', json('POST', { pointId }))

export const closeRecyclingSession = (sessionId: string) =>
  request<void>(`/recycling/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' })

export const getEntity = (entityId: string) => request<Entity>(`/entities/${encodeURIComponent(entityId)}`)

const id = encodeURIComponent

export const getDpp = (dppId: string) =>
  request<DppRecord>(`/dpp/${id(dppId)}`, { headers: { Accept: 'application/json' } })

export interface DppPage {
  items: DppRecord[]
  nextCursor?: string | null
}

/** Uploads a signed DPP credential. The JWT goes as the raw body: PT2 hashes those exact bytes. */
export const registerDpp = (jwt: string) =>
  request<DppRecord>('/dpp', { method: 'POST', body: jwt, headers: { 'Content-Type': 'application/vc+jwt' } })

/** The DPPs the signed-in entity can see (a manufacturer only gets its own). */
export function listDpps(cursor?: string | null, limit = 20) {
  const q = new URLSearchParams({ limit: String(limit) })
  if (cursor) q.set('cursor', cursor)
  return request<DppPage>(`/dpp?${q}`)
}

export const listDppEvents = (dppId: string) => request<DppEvent[]>(`/dpp/${id(dppId)}/events`)

/** Uploads a signed lifecycle event (DTE). PT2 works out the new status from it; the JWT goes as is. */
export const addDppEvent = (dppId: string, jwt: string) =>
  request<DppEvent>(`/dpp/${id(dppId)}/events`, { method: 'POST', body: jwt, headers: { 'Content-Type': 'application/vc+jwt' } })

export const createDeposit = (body: DepositCreate, idempotencyKey: string) =>
  request<Deposit>('/recycling/deposits', { ...json('POST', body), headers: { 'Idempotency-Key': idempotencyKey } })

export async function identifyProduct(image: Blob): Promise<IdentifyResult> {
  const form = new FormData()
  form.append('image', image, 'photo.jpg')
  const result = await request<{ dppId?: unknown; classification?: Record<string, unknown> | null } | undefined>(
    '/ml/identify', { method: 'POST', body: form })
  const c = result?.classification
  if (typeof result?.dppId !== 'string' || !c || typeof c.materialCategory !== 'string'
    || typeof c.confidence !== 'number' || typeof c.modelVersion !== 'string') {
    throw new ApiError(502, 'Bad Gateway', 'ML returned no product')
  }
  // PT2 rejects any extra field in the classification, so only these three go on.
  return {
    dppId: result.dppId,
    classification: {
      materialCategory: c.materialCategory as Classification['materialCategory'],
      confidence: c.confidence,
      modelVersion: c.modelVersion,
    },
  }
}
