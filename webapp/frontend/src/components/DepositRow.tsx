import { useState } from 'react'
import type { Deposit } from '../api/endpoints'
import { reasonLabel } from '../lib/deposits'
import { formatDateTime, shortHash } from '../lib/format'
import { formatTokenAmount, TOKEN_SYMBOL } from '../lib/tokens'
import { CategoryBadge, CategoryIcon } from './CategoryBadge'
import { CopyIcon } from './icons'

const REWARD_STATUS = {
  CONFIRMED: { label: 'Confirmed', className: 'bg-brand-100 text-brand-800' },
  PENDING: { label: 'Pending', className: 'bg-amber-100 text-amber-800' },
  FAILED: { label: 'Failed', className: 'bg-red-100 text-red-700' },
} as const

function ResultPill({ deposit }: { deposit: Deposit }) {
  const accepted = deposit.result === 'ACCEPTED'
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${accepted ? 'bg-brand-100 text-brand-800' : 'bg-red-100 text-red-700'}`}>
      {accepted ? 'Accepted' : 'Rejected'}
    </span>
  )
}

function Amount({ deposit }: { deposit: Deposit }) {
  if (deposit.result !== 'ACCEPTED' || !deposit.reward?.amount) {
    return <span className="text-sm font-medium text-slate-400">No reward</span>
  }
  return (
    <span className="font-bold text-brand-700 tabular-nums">
      +{formatTokenAmount(deposit.reward.amount)} {TOKEN_SYMBOL}
    </span>
  )
}

/** Compact row for the dashboard's recent activity. */
export function DepositSummaryRow({ deposit }: { deposit: Deposit }) {
  const category = deposit.classification?.materialCategory
  return (
    <li className="flex items-center gap-3 py-3">
      <CategoryIcon category={category} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          {category && <CategoryBadge category={category} />}
          {deposit.result === 'REJECTED' && <ResultPill deposit={deposit} />}
        </div>
        <p className="mt-0.5 text-xs text-slate-500">{formatDateTime(deposit.createdAt)}</p>
      </div>
      <Amount deposit={deposit} />
    </li>
  )
}

/** Full row for the history page: result, reasons, reward status and transaction. */
export function DepositRow({ deposit }: { deposit: Deposit }) {
  const category = deposit.classification?.materialCategory
  const reward = deposit.result === 'ACCEPTED' ? deposit.reward : null
  return (
    <li className="flex flex-wrap items-start gap-4 p-4 sm:flex-nowrap">
      <CategoryIcon category={category} className="h-12 w-12 text-2xl" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          {category && <CategoryBadge category={category} />}
          <ResultPill deposit={deposit} />
        </div>
        <p className="mt-1 text-sm text-slate-600">{formatDateTime(deposit.createdAt)}</p>
        {deposit.result === 'REJECTED' && deposit.reasons.length > 0 && (
          <ul className="mt-1 space-y-0.5 text-sm text-red-700">
            {deposit.reasons.map((r) => <li key={r}>{reasonLabel(r)}</li>)}
          </ul>
        )}
      </div>
      <div className="flex flex-col items-end gap-1 text-right">
        <Amount deposit={deposit} />
        {reward?.status && (
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${REWARD_STATUS[reward.status].className}`}>
            {REWARD_STATUS[reward.status].label}
          </span>
        )}
        {reward?.txHash && <CopyHash hash={reward.txHash} />}
      </div>
    </li>
  )
}

function CopyHash({ hash }: { hash: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      onClick={() => navigator.clipboard?.writeText(hash).then(() => {
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      }).catch(() => {})}
      className="inline-flex items-center gap-1 font-mono text-xs text-slate-500 hover:text-slate-800"
      title={hash}
    >
      {copied ? <span className="font-sans text-brand-700">Copied</span> : shortHash(hash, 8, 6)}
      <CopyIcon className="h-3.5 w-3.5" />
    </button>
  )
}
