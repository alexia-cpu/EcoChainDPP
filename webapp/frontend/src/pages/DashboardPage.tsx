import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { listMyDeposits, type Deposit, type User } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { DepositSummaryRow } from '../components/DepositRow'
import { ArrowRightIcon, CameraIcon, HistoryIcon, QrIcon, UploadIcon } from '../components/icons'
import { PointQrCard } from '../features/points/PointQrCard'
import { RecyclingPointsSection } from '../features/points/RecyclingPointsSection'

type Role = User['roles'][number]

/** What each role comes here to do; with several roles, the first match wins (Hacendado is maker and logistics). */
const GREETINGS: [Role, string][] = [
  ['CITIZEN', 'What are you recycling today?'],
  ['RECYCLING_POINT', 'Scan the items citizens bring in to recycle them.'],
  ['MANUFACTURER', 'Register your products and ship them to the stores.'],
  ['RETAILER', 'Record the packages that reach your store and the ones you sell.'],
  ['LOGISTICS', 'Record the packages you ship and deliver.'],
  ['ADMIN', 'Here are the recycling points of the network.'],
]

function greeting(roles: Role[]): string {
  return GREETINGS.find(([r]) => roles.includes(r))?.[1] ?? 'Welcome to EcoChainDPP.'
}

export function DashboardPage() {
  const { user } = useAuth()
  const [recent, setRecent] = useState<Deposit[] | null>(null)
  const isCitizen = user?.roles.includes('CITIZEN') ?? false
  const isPoint = user?.roles.includes('RECYCLING_POINT') ?? false
  const isManufacturer = user?.roles.includes('MANUFACTURER') ?? false
  // Companies in the supply chain move packages along it by uploading signed events (DTE).
  const inSupplyChain = user?.roles.some((r) => r === 'MANUFACTURER' || r === 'LOGISTICS' || r === 'RETAILER') ?? false
  // Points and companies don't need the map of recycling points.
  const seesPoints = isCitizen || (user?.roles.includes('ADMIN') ?? false)

  useEffect(() => {
    if (!isCitizen) return
    listMyDeposits(null, 3).then((p) => setRecent(p.items.slice(0, 3))).catch(() => setRecent([]))
  }, [isCitizen])

  const firstName = user?.displayName.split(' ')[0] ?? ''

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl">Hi, {firstName} 👋</h1>
        <p className="mt-1 text-slate-600">{greeting(user?.roles ?? [])}</p>
      </div>

      {isCitizen && <div className="grid gap-4 md:grid-cols-2">
        <Link to="/scan"
          className="group relative overflow-hidden rounded-2xl bg-gradient-to-br from-brand-600 to-emerald-800 p-6 text-white shadow-lg shadow-brand-900/10 transition hover:-translate-y-0.5 hover:shadow-xl">
          <div className="absolute -top-8 -right-8 h-40 w-40 rounded-full bg-white/10" />
          <div className="absolute -right-2 -bottom-12 h-32 w-32 rounded-full bg-white/5" />
          <span className="relative flex h-14 w-14 items-center justify-center rounded-2xl bg-white/15 ring-1 ring-white/25">
            <QrIcon className="h-7 w-7" />
          </span>
          <h2 className="relative mt-5 text-xl font-bold">Start recycling</h2>
          <p className="relative mt-1 max-w-xs text-brand-50/90">Scan the QR code on a recycling point, then drop your items in. You earn ECO for each one accepted.</p>
          <span className="relative mt-6 inline-flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-semibold text-brand-800">
            Scan point QR <ArrowRightIcon className="h-4 w-4 transition group-hover:translate-x-0.5" />
          </span>
        </Link>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-700">
                <HistoryIcon className="h-7 w-7" />
              </span>
              <div>
                <h2 className="text-xl font-bold text-slate-900">History</h2>
                <p className="text-sm text-slate-500">Your latest recycling activity</p>
              </div>
            </div>
            <Link to="/history" className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold whitespace-nowrap text-brand-700 hover:underline">
              View all <ArrowRightIcon className="h-4 w-4" />
            </Link>
          </div>
          <ul className="mt-4 divide-y divide-slate-100">
            {recent === null && <li className="py-3 text-sm text-slate-400">Loading…</li>}
            {recent?.length === 0 && <li className="py-3 text-sm text-slate-500">No deposits yet. Scan a recycling point to start.</li>}
            {recent?.map((d) => <DepositSummaryRow key={d.depositId} deposit={d} />)}
          </ul>
        </div>
      </div>}

      {isPoint && user?.entityId && <PointQrCard entityId={user.entityId} />}

      {(isCitizen || isPoint) && (
        <Link to="/identify"
          className="group flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
            <CameraIcon className="h-7 w-7" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-xl font-bold text-slate-900">{isPoint ? 'Identify a product' : 'Scan a package'}</span>
            <span className="block text-sm text-slate-500">
              {isPoint
                ? "Scan the QR code of an item a citizen hands in and mark it as recycled."
                : 'Scan the QR code on a package to see its passport and how to recycle it.'}
            </span>
          </span>
          <ArrowRightIcon className="h-5 w-5 shrink-0 text-brand-700 transition group-hover:translate-x-0.5" />
        </Link>
      )}

      {isManufacturer && (
        <Link to="/register-dpp"
          className="group flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
            <UploadIcon className="h-7 w-7" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-xl font-bold text-slate-900">Register a DPP</span>
            <span className="block text-sm text-slate-500">Upload a signed product passport, print its QR and see your DPPs.</span>
          </span>
          <ArrowRightIcon className="h-5 w-5 shrink-0 text-brand-700 transition group-hover:translate-x-0.5" />
        </Link>
      )}

      {inSupplyChain && (
        <Link to="/update-status"
          className="group flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
            <UploadIcon className="h-7 w-7" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-xl font-bold text-slate-900">Update a package's status</span>
            <span className="block text-sm text-slate-500">Upload the signed event (DTE) when a package is shipped, received or sold, and see your packages.</span>
          </span>
          <ArrowRightIcon className="h-5 w-5 shrink-0 text-brand-700 transition group-hover:translate-x-0.5" />
        </Link>
      )}

      {seesPoints && <RecyclingPointsSection />}
    </div>
  )
}
