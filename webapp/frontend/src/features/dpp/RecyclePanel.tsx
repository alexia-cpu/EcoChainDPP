import { useState } from 'react'
import { Link } from 'react-router'
import type { DppRecord, User } from '../../api/endpoints'
import { RecycleIcon } from '../../components/icons'
import { WASTE_STREAMS } from '../../lib/dpp'

/** "Recycle": which container the item goes to and how to earn ECO for it. Hidden once recycled. */
export function RecyclePanel({ dpp, user }: { dpp: DppRecord; user: User | null }) {
  const [open, setOpen] = useState(false)
  if (dpp.status === 'RECYCLED') return null
  const c = dpp.decoded?.credentialSubject?.characteristics
  const stream = c ? WASTE_STREAMS[c.wasteStream] : undefined
  const recyclable = c?.recyclable !== false

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}
        className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3 font-semibold text-white shadow-sm hover:bg-brand-700 sm:w-auto">
        <RecycleIcon className="h-5 w-5" /> Recycle
      </button>
    )
  }

  return (
    <div className="rounded-2xl border border-brand-200 bg-brand-50 p-5">
      <h2 className="flex items-center gap-2 text-base font-bold text-brand-900">
        <RecycleIcon className="h-5 w-5" /> {recyclable ? 'How to recycle it' : "This item isn't recyclable"}
      </h2>
      {recyclable && stream && (
        <p className="mt-3 flex items-center gap-3 font-semibold text-slate-900">
          <span className={`h-6 w-6 shrink-0 rounded-md ${stream.className}`} aria-hidden="true" /> {stream.label}
        </p>
      )}
      {c?.recyclingInstructions && <p className="mt-2 text-sm text-slate-700">{c.recyclingInstructions}</p>}
      {recyclable && (
        <div className="mt-4 border-t border-brand-200 pt-4 text-sm text-slate-700">
          <p>Take it to a recycling point and scan the point's QR to earn ECO.</p>
          {user && !user.roles.includes('CITIZEN') ? (
            <p className="mt-2 text-slate-500">ECO rewards are for citizen accounts.</p>
          ) : user ? (
            <Link to="/scan" className="mt-3 inline-block rounded-lg bg-brand-600 px-4 py-2 font-semibold text-white hover:bg-brand-700">
              Scan a recycling point
            </Link>
          ) : (
            <Link to="/login" className="mt-3 inline-block rounded-lg bg-brand-600 px-4 py-2 font-semibold text-white hover:bg-brand-700">
              Sign in to earn ECO
            </Link>
          )}
        </div>
      )}
    </div>
  )
}
