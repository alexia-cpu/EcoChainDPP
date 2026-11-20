import type { ReactNode } from 'react'
import { Navigate } from 'react-router'
import type { User } from '../api/endpoints'
import { useAuth } from './AuthContext'

type Role = User['roles'][number]

/** Inside ProtectedRoute: shows `children` only to accounts with one of the roles, others go home. */
export function RoleRoute({ role, children }: { role: Role | Role[]; children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return null
  const allowed = Array.isArray(role) ? role : [role]
  if (!user?.roles.some((r) => allowed.includes(r))) return <Navigate to="/" replace />
  return children
}
