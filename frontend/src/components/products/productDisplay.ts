import type { CoordinationPosition, DeceptionAnswerValue, ProductMarking, ProductStatus } from '../../types/workspace'

export const ANSWERS: { key: DeceptionAnswerValue; label: string }[] = [
  { key: 'no', label: 'No' },
  { key: 'partly', label: 'Partly' },
  { key: 'yes', label: 'Yes' },
  { key: 'unknown', label: 'Unknown' },
]

export const LEVELS = {
  low: { label: 'Low deception risk', tone: 'text-status-good', bar: 'bg-status-good' },
  moderate: { label: 'Moderate deception risk', tone: 'text-status-warning', bar: 'bg-status-warning' },
  high: { label: 'High deception risk', tone: 'text-status-critical', bar: 'bg-status-critical' },
} as const

export const riskLevel = (pct: number): keyof typeof LEVELS => (pct < 25 ? 'low' : pct < 50 ? 'moderate' : 'high')

export const STATUSES: Record<ProductStatus, { label: string; tone: string }> = {
  draft: { label: 'Draft', tone: 'border-charcoal-500 text-slate-300' },
  coordination: { label: 'In coordination', tone: 'border-status-warning/60 text-status-warning' },
  published: { label: 'Published', tone: 'border-status-good/60 text-status-good' },
  withdrawn: { label: 'Withdrawn', tone: 'border-status-critical/60 text-status-critical' },
}

export const MARKINGS: { key: ProductMarking; label: string; tone: string }[] = [
  { key: 'unclassified', label: 'Unclassified', tone: 'bg-status-good/15 text-status-good border-status-good/50' },
  { key: 'internal', label: 'Internal', tone: 'bg-accent-500/15 text-accent-400 border-accent-500/50' },
  { key: 'restricted', label: 'Restricted', tone: 'bg-status-critical/15 text-status-critical border-status-critical/50' },
]
export const markingMeta = (m: string) => MARKINGS.find((x) => x.key === m) ?? MARKINGS[1]

export const POSITIONS: { key: CoordinationPosition; label: string; tone: string }[] = [
  { key: 'concur', label: 'Concur', tone: 'text-status-good' },
  { key: 'concur_with_comment', label: 'Concur with comment', tone: 'text-status-warning' },
  { key: 'non_concur', label: 'Do not concur', tone: 'text-status-critical' },
]
export const positionMeta = (p: CoordinationPosition | null) =>
  p ? POSITIONS.find((x) => x.key === p)! : { key: null, label: 'Not yet answered', tone: 'text-slate-400' }
