import type { CategoryCount } from './ActivityCharts'

/** Round an axis maximum up to 1, 2 or 5 × 10^n so the ticks are clean numbers. */
export function niceMax(value: number): number {
  if (value <= 0) return 1
  const exp = 10 ** Math.floor(Math.log10(value))
  const f = value / exp
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * exp
}

const compact = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 })
export const fmtCount = (n: number) => (Math.abs(n) < 10_000 ? n.toLocaleString() : compact.format(n))

// Fixed row order for the priority mix: most urgent first, any priority this
// list does not know next, "not set" last -- never re-sorted by count.
// Event triage uses critical/high/medium/low; seeded and investigation data also use urgent/normal.
const PRIORITY_ORDER = ['critical', 'urgent', 'high', 'medium', 'normal', 'low']

export function priorityRows(rows: { priority: string; count: number }[]): CategoryCount[] {
  const rank = (p: string) => (p === 'unset' ? 1000 : PRIORITY_ORDER.indexOf(p) === -1 ? 500 : PRIORITY_ORDER.indexOf(p))
  return [...rows]
    .sort((a, b) => rank(a.priority) - rank(b.priority) || a.priority.localeCompare(b.priority))
    .map((r) => ({ key: r.priority, label: r.priority === 'unset' ? 'Not set' : r.priority[0].toUpperCase() + r.priority.slice(1), count: r.count }))
}
