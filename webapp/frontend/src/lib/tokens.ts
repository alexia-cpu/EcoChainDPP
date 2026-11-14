// Token amounts arrive as strings in minimal units. The ECO token (PT5's EcoChainRegistry) has
// 0 decimals, so a unit is one whole ECO; `decimals` stays a parameter in case that changes.
export const TOKEN_SYMBOL = 'ECO'
export const TOKEN_DECIMALS = 0

const DISPLAY_DECIMALS = 2

export function formatTokenAmount(raw: string | null | undefined, decimals = TOKEN_DECIMALS): string {
  if (raw == null || !/^\d+$/.test(raw)) return '—'
  const units = BigInt(raw)
  const base = 10n ** BigInt(decimals)
  const whole = units / base
  // Truncate (never round up) so a balance is never shown higher than it is.
  const fraction = ((units % base) * 10n ** BigInt(DISPLAY_DECIMALS)) / base
  if (whole === 0n && fraction === 0n) return units === 0n ? '0' : '<0.01'
  const fractionText = fraction.toString().padStart(DISPLAY_DECIMALS, '0').replace(/0+$/, '')
  const wholeText = whole.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return fractionText ? `${wholeText}.${fractionText}` : wholeText
}
