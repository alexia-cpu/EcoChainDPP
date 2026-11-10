import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { updateMe } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { formatTokenAmount, TOKEN_SYMBOL } from '../lib/tokens'
import { isEthAddress } from '../lib/wallet'
import { FormError, FormField, SubmitButton } from './FormField'
import { CoinIcon, CopyIcon } from './icons'
import { Modal } from './Modal'

export function WalletBadge() {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  if (!user) return null

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        aria-label="Open wallet"
        className="flex items-center gap-2 rounded-full border border-brand-200 bg-brand-50 py-1.5 pr-3 pl-1.5 transition hover:border-brand-300 hover:bg-brand-100"
      >
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-600 text-white">
          <CoinIcon className="h-4 w-4" />
        </span>
        <span className="text-sm font-bold text-slate-900 tabular-nums">
          {formatTokenAmount(user.tokenBalance)} <span className="font-semibold text-brand-700">{TOKEN_SYMBOL}</span>
        </span>
      </button>
      {open && <WalletDialog onClose={() => setOpen(false)} />}
    </>
  )
}

function WalletDialog({ onClose }: { onClose(): void }) {
  const { user } = useAuth()
  const [editing, setEditing] = useState(!user?.walletAddress)
  if (!user) return null

  return (
    <Modal title="Your wallet" onClose={onClose}>
      <div className="space-y-5">
        <div className="rounded-xl bg-gradient-to-br from-brand-600 to-emerald-800 p-5 text-white">
          <p className="text-sm text-brand-50/80">Balance</p>
          <p className="mt-1 text-4xl font-bold tabular-nums">
            {formatTokenAmount(user.tokenBalance)} <span className="text-xl font-semibold">{TOKEN_SYMBOL}</span>
          </p>
        </div>
        {editing ? (
          <AddressForm current={user.walletAddress ?? ''} onDone={() => setEditing(false)}
            onCancel={user.walletAddress ? () => setEditing(false) : undefined} />
        ) : (
          <div>
            <div className="mb-1 flex items-center justify-between">
              <p className="text-sm font-medium text-slate-700">Wallet address</p>
              <button onClick={() => setEditing(true)} className="text-sm font-medium text-brand-700 hover:underline">
                Change
              </button>
            </div>
            <AddressField address={user.walletAddress!} />
            <p className="mt-2 text-xs text-slate-500">Tokens you earn by recycling are sent to this address.</p>
          </div>
        )}
      </div>
    </Modal>
  )
}

function AddressForm({ current, onDone, onCancel }: { current: string; onDone(): void; onCancel?: () => void }) {
  const { setUser } = useAuth()
  const [address, setAddress] = useState(current)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const value = address.trim()
    if (!isEthAddress(value)) {
      setError('Enter an address that starts with 0x followed by 40 hexadecimal characters.')
      return
    }
    setError(null)
    setPending(true)
    try {
      setUser(await updateMe({ walletAddress: value }))
      onDone()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server')
    } finally {
      setPending(false)
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-3">
      {!current && (
        <p className="text-sm text-slate-600">Add the wallet address where you want to receive your ECO tokens.</p>
      )}
      <FormField label="Wallet address" name="walletAddress" placeholder="0x…" autoComplete="off" spellCheck={false}
        value={address} onChange={(e) => setAddress(e.target.value)} />
      <FormError message={error} />
      <div className="flex gap-3">
        {onCancel && (
          <button type="button" onClick={onCancel}
            className="flex-1 rounded-lg border border-slate-300 px-4 py-2.5 font-medium hover:bg-slate-50">
            Cancel
          </button>
        )}
        <div className="flex-1"><SubmitButton pending={pending}>Save address</SubmitButton></div>
      </div>
    </form>
  )
}

function AddressField({ address }: { address: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2 pl-3">
      <code className="min-w-0 flex-1 font-mono text-xs break-all text-slate-800 select-all">{address}</code>
      <button
        onClick={() =>
          navigator.clipboard?.writeText(address).then(() => {
            setCopied(true)
            setTimeout(() => setCopied(false), 1500)
          }).catch(() => {})
        }
        className="flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-slate-600 hover:bg-white hover:text-slate-900"
      >
        <CopyIcon className="h-3.5 w-3.5" />
        {copied ? 'Copied' : 'Copy'}
      </button>
    </div>
  )
}
