/** Format a Decimal string as USD currency. */
export function usd(value: string | number, decimals = 2): string {
  const n = typeof value === 'string' ? parseFloat(value) : value
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(n)
}

/** Format a Decimal string as a percentage (already 0–100). */
export function pct(value: string | number, decimals = 1): string {
  const n = typeof value === 'string' ? parseFloat(value) : value
  return `${n.toFixed(decimals)}%`
}

/** Days to expiration from an ISO date string. */
export function dte(expiration: string): number {
  const exp = new Date(expiration + 'T00:00:00')
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return Math.round((exp.getTime() - today.getTime()) / (1000 * 60 * 60 * 24))
}

/** Short month label for a {year, month} tuple. */
export function monthLabel(year: number, month: number): string {
  return new Date(year, month - 1, 1).toLocaleString('en-US', {
    month: 'short',
    year: '2-digit',
  })
}
