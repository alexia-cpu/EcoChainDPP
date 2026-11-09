import { request, setTokens, type Tokens } from './client'
import type { components } from './schema'

type Schemas = components['schemas']
export type User = Schemas['User']
export type Deposit = Schemas['Deposit']
export type RejectionReason = Schemas['RejectionReason']
export type MaterialCategory = Schemas['MaterialCategory']
export type RecyclingSession = Schemas['RecyclingSession']
export type Entity = Schemas['Entity']
export type TokenPair = Schemas['TokenPair']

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
