/** Formatting helpers. Currency and locale always come from the signed-in user's settings. */

export type MoneyOptions = { currency: string; locale: string; compact?: boolean; decimals?: boolean }

export function formatMoney(value: number, { currency, locale, compact = false, decimals = false }: MoneyOptions): string {
  try {
    return new Intl.NumberFormat(locale, {
      style: 'currency',
      currency,
      notation: compact ? 'compact' : 'standard',
      maximumFractionDigits: compact ? 1 : decimals ? 2 : 0,
      minimumFractionDigits: decimals && !compact ? 2 : 0,
    }).format(value)
  } catch {
    return `${currency} ${value.toFixed(decimals ? 2 : 0)}`
  }
}

export function formatDate(iso: string, locale: string, options: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }): string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Intl.DateTimeFormat(locale, options).format(new Date(y, m - 1, d))
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  return value === null || value === undefined ? '—' : `${value.toFixed(digits)}%`
}

export function currentMonth(today = new Date()): string {
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`
}

export function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split('-').map(Number)
  const index = y * 12 + (m - 1) + delta
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`
}

export function monthEnd(month: string): string {
  const [y, m] = month.split('-').map(Number)
  return `${month}-${String(new Date(y, m, 0).getDate()).padStart(2, '0')}`
}

export function monthLabel(month: string, locale: string, short = false): string {
  const [y, m] = month.split('-').map(Number)
  return new Intl.DateTimeFormat(locale, { month: short ? 'short' : 'long', year: short ? '2-digit' : 'numeric' }).format(new Date(y, m - 1, 1))
}

export function daysUntil(iso: string, today = new Date()): number {
  const [y, m, d] = iso.split('-').map(Number)
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.round((new Date(y, m - 1, d).getTime() - start.getTime()) / 86_400_000)
}
