import { Link, Outlet } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { Logo } from './Logo'

/** Layout for pages anyone can open without signing in (a product passport). */
export function PublicLayout() {
  const { user, loading } = useAuth()
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-[1050] border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between gap-3 px-4">
          <Link to="/" aria-label="EcoChainDPP home"><Logo /></Link>
          {!loading && (
            <Link to={user ? '/' : '/login'} className="text-sm font-semibold text-brand-700 hover:underline">
              {user ? 'Back to app' : 'Sign in'}
            </Link>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6 sm:py-8">
        <Outlet />
      </main>
    </div>
  )
}
