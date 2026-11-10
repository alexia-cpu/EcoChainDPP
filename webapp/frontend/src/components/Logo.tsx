// The logo image lives in public/logo.svg — replace that file to rebrand the whole app.
export function Logo({ className = '' }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <img src="/logo.svg" alt="" className="h-8 w-8" />
      <span className="text-lg font-bold tracking-tight text-slate-900">
        EcoChain<span className="text-brand-600">DPP</span>
      </span>
    </span>
  )
}
