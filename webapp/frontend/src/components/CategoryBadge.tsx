import type { MaterialCategory } from '../api/endpoints'

// One style per PT1 model class (MaterialCategory in api/openapi.yaml).
export const CATEGORY_STYLES: Record<MaterialCategory, { label: string; emoji: string; badge: string; color: string }> = {
  plastic: { label: 'Plastic', emoji: '🧴', badge: 'bg-yellow-100 text-yellow-800 ring-yellow-200', color: '#eab308' },
  glass: { label: 'Glass', emoji: '🍾', badge: 'bg-green-100 text-green-800 ring-green-200', color: '#16a34a' },
  cardboard: { label: 'Cardboard', emoji: '📦', badge: 'bg-blue-100 text-blue-800 ring-blue-200', color: '#2563eb' },
  metal: { label: 'Metal', emoji: '🥫', badge: 'bg-slate-200 text-slate-700 ring-slate-300', color: '#64748b' },
  battery: { label: 'Battery', emoji: '🔋', badge: 'bg-red-100 text-red-800 ring-red-200', color: '#dc2626' },
  clothes: { label: 'Clothes', emoji: '👕', badge: 'bg-purple-100 text-purple-800 ring-purple-200', color: '#9333ea' },
}

export function CategoryBadge({ category }: { category: MaterialCategory }) {
  const s = CATEGORY_STYLES[category]
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${s.badge}`}>
      <span aria-hidden="true">{s.emoji}</span>
      {s.label}
    </span>
  )
}

export function CategoryIcon({ category, className = 'h-10 w-10 text-xl' }: { category?: MaterialCategory; className?: string }) {
  const s = category ? CATEGORY_STYLES[category] : null
  return (
    <span className={`flex shrink-0 items-center justify-center rounded-xl ring-1 ${s?.badge ?? 'bg-slate-100 ring-slate-200'} ${className}`} aria-hidden="true">
      {s?.emoji ?? '♻️'}
    </span>
  )
}
