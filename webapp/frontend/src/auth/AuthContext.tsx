import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { getAccessToken, setTokens, setUnauthorizedHandler } from '../api/client'
import * as api from '../api/endpoints'
import type { User } from '../api/endpoints'

interface AuthState {
  user: User | null
  loading: boolean
  login(email: string, password: string): Promise<void>
  register(displayName: string, email: string, password: string): Promise<void>
  logout(): void
  setUser(u: User): void
  /** Re-reads the profile, e.g. to pick up a new token balance. */
  refreshUser(): Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // The client calls this when a 401 survives a token refresh: back to the login screen.
    setUnauthorizedHandler(() => setUser(null))
    if (!getAccessToken()) {
      setLoading(false)
      return
    }
    api
      .getMe()
      .then(setUser)
      // A rejected session is already cleared by the client (definitive 401). Any other failure,
      // like the API being unreachable, keeps the saved tokens so a reload can recover.
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    await api.login(email, password)
    setUser(await api.getMe())
  }, [])

  // Registration returns the new user but no tokens, so we log in right after.
  const register = useCallback(
    async (displayName: string, email: string, password: string) => {
      await api.register({ displayName, email, password })
      await login(email, password)
    },
    [login],
  )

  // The contract has no logout endpoint: dropping the tokens ends the session on this device.
  const logout = useCallback(() => {
    setTokens(null)
    setUser(null)
  }, [])

  const refreshUser = useCallback(async () => {
    setUser(await api.getMe())
  }, [])

  const value = useMemo(
    () => ({ user, loading, login, register, logout, setUser, refreshUser }),
    [user, loading, login, register, logout, refreshUser],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
