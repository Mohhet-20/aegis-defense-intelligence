import type { CauseCategory, CauseStatus, Quadrant, ScenarioMatrix } from '../../types/workspace'

export const CATEGORIES: { key: CauseCategory; label: string }[] = [
  { key: 'evidence', label: 'Evidence' },
  { key: 'source', label: 'Source' },
  { key: 'assumption', label: 'Assumption' },
  { key: 'deception', label: 'Deception' },
  { key: 'bias', label: 'Bias' },
  { key: 'events', label: 'Events' },
  { key: 'other', label: 'Other' },
]
export const categoryLabel = (k: string) => CATEGORIES.find((c) => c.key === k)?.label ?? k

export const SCALE = ['Low', 'Medium', 'High'] as const

export const CAUSE_STATUS: Record<CauseStatus, { label: string; tone: string }> = {
  open: { label: 'Open', tone: 'border-status-warning/60 text-status-warning' },
  mitigated: { label: 'Mitigated', tone: 'border-status-good/60 text-status-good' },
  dismissed: { label: 'Dismissed', tone: 'border-charcoal-500 text-slate-400' },
}

/** Risk band for likelihood x impact (1-9): 6+ high, 3-4 medium, else low. */
export function riskBand(risk: number): { label: string; cell: string; text: string } {
  if (risk >= 6) return { label: 'High', cell: 'bg-status-critical/25 border-status-critical/60', text: 'text-status-critical' }
  if (risk >= 3) return { label: 'Medium', cell: 'bg-status-warning/20 border-status-warning/50', text: 'text-status-warning' }
  return { label: 'Low', cell: 'bg-charcoal-700/60 border-charcoal-600', text: 'text-slate-300' }
}

export const QUADRANT_ORDER: Quadrant[] = ['low_high', 'high_high', 'low_low', 'high_low']  // reading order on screen

/** A future's name, or a description from its two axis ends when it has none yet. */
export function futureName(m: Pick<ScenarioMatrix, 'x' | 'y' | 'quadrants'>, q: Quadrant): string {
  const t = m.quadrants[q]?.title
  if (t) return t
  const [xs, ys] = q.split('_') as ['high' | 'low', 'high' | 'low']
  return `${m.x[xs]} / ${m.y[ys]}`
}
