import { Link } from 'react-router'
import { AccountMenu } from './AccountMenu'
import { Logo } from './Logo'
import { WalletBadge } from './WalletBadge'

export function TopBar() {
  return (
    <header className="sticky top-0 z-[1050] border-b border-slate-200 bg-white/90 backdrop-blur print:hidden">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4">
        <Link to="/" aria-label="EcoChainDPP home"><Logo /></Link>
        <div className="flex items-center gap-2 sm:gap-3">
          <WalletBadge />
          <AccountMenu />
        </div>
      </div>
    </header>
  )
}
