import type { LifecycleStatus, WasteStream } from '../api/endpoints'

/** One line of a two-column table. */
export interface Row {
  label: string
  value: string
}

/** Builds table rows, skipping values that are missing or empty (0 and false are kept). */
export function rows(pairs: [string, unknown][]): Row[] {
  return pairs
    .filter(([, v]) => v !== null && v !== undefined && v !== '')
    .map(([label, v]) => ({ label, value: String(v) }))
}

/** Every leaf of a JSON value with its path, e.g. `a.b[0].c` → `1`. */
export function flattenLeaves(value: unknown, prefix = ''): Row[] {
  if (Array.isArray(value)) return value.flatMap((v, i) => flattenLeaves(v, `${prefix}[${i}]`))
  if (value !== null && typeof value === 'object') {
    return Object.entries(value).flatMap(([k, v]) => flattenLeaves(v, prefix ? `${prefix}.${k}` : k))
  }
  if (value === null || value === undefined) return []
  return [{ label: prefix, value: String(value) }]
}

const STATUS: Record<LifecycleStatus, string> = {
  MANUFACTURED: 'Manufactured',
  IN_TRANSIT: 'In transit',
  IN_STORE: 'In store',
  SOLD: 'Sold',
  REUSED: 'Reused',
  RECYCLED: 'Recycled',
}

export function statusLabel(s: LifecycleStatus): string {
  return STATUS[s] ?? s
}

/** The container each waste stream goes to (Spanish collection system), with its colour. */
export const WASTE_STREAMS: Record<WasteStream, { label: string; className: string }> = {
  YELLOW: { label: 'Yellow bin (plastics and cans)', className: 'bg-yellow-400' },
  GREEN: { label: 'Green bin (glass)', className: 'bg-green-600' },
  BLUE: { label: 'Blue bin (paper and cardboard)', className: 'bg-blue-600' },
  BROWN: { label: 'Brown bin (organic)', className: 'bg-amber-800' },
  GREY: { label: 'Grey bin (general waste)', className: 'bg-slate-500' },
  CLEAN_POINT: { label: 'Recycling point', className: 'bg-brand-600' },
}

const UNITS: Record<string, string> = { GRM: 'g', MLT: 'ml', KGM: 'kg' }

/** UN/CEFACT unit code → symbol, or the code itself when unknown. */
export function unitLabel(code: string): string {
  return UNITS[code] ?? code
}

export function percent(fraction: number): string {
  return `${Math.round(fraction * 100)} %`
}
