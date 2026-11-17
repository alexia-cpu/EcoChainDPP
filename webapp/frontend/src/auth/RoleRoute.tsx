import type { ReactNode } from 'react'
import { Navigate } from 'react-router'
import type { User } from '../api/endpoints'
import { useAuth } from './AuthContext'

type Role = User['roles'][number]

/** Inside ProtectedRoute: shows `children` only to accounts with `role`, others go home. */
export function RoleRoute({ role, children }: { role: Role; children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return null
  if (!user?.roles.includes(role)) return <Navigate to="/" replace />
  return children
}
