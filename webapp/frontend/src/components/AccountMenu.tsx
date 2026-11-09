import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { EditProfileDialog } from './EditProfileDialog'
import { ChevronDownIcon, LogOutIcon, UserIcon } from './icons'

export function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('') || '?'
}

export function AccountMenu() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false)
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!user) return null

  const item = 'flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-100'

  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open}
        className="flex items-center gap-1.5 rounded-full p-1 pr-2 hover:bg-slate-100">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-800 text-sm font-semibold text-white">
          {initials(user.displayName)}
        </span>
        <ChevronDownIcon className={`h-4 w-4 text-slate-500 transition ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div role="menu" className="absolute right-0 z-[1100] mt-2 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-xl">
          <div className="border-b border-slate-100 px-3 pt-1 pb-3">
            <p className="font-semibold text-slate-900">{user.displayName}</p>
            <p className="truncate text-sm text-slate-500">{user.email}</p>
          </div>
          <div className="py-1">
            <button role="menuitem" className={item} onClick={() => { setEditing(true); setOpen(false) }}>
              <UserIcon className="h-4 w-4 text-slate-500" /> Edit profile
            </button>
          </div>
          <div className="border-t border-slate-100 pt-1">
            <button role="menuitem" className={`${item} text-red-600 hover:bg-red-50`}
              onClick={() => { logout(); navigate('/login') }}>
              <LogOutIcon className="h-4 w-4" /> Log out
            </button>
          </div>
        </div>
      )}

      {editing && <EditProfileDialog onClose={() => setEditing(false)} />}
    </div>
  )
}
