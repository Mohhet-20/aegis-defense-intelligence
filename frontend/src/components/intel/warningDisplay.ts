import type { IndicatorStatus, RequirementStatus, WarningLevel } from '../../types/workspace'

export const LEVELS: { key: WarningLevel; label: string; bar: string; text: string; border: string }[] = [
  { key: 'low', label: 'Low', bar: 'bg-status-good', text: 'text-status-good', border: 'border-status-good/60' },
  { key: 'elevated', label: 'Elevated', bar: 'bg-status-warning', text: 'text-status-warning', border: 'border-status-warning/60' },
  { key: 'high', label: 'High', bar: 'bg-status-serious', text: 'text-status-serious', border: 'border-status-serious/60' },
  { key: 'critical', label: 'Critical', bar: 'bg-status-critical', text: 'text-status-critical', border: 'border-status-critical/60' },
]

export function levelMeta(level: WarningLevel) {
  return LEVELS.find((l) => l.key === level) ?? LEVELS[0]
}

export const INDICATOR_STATUSES: { key: IndicatorStatus; label: string; hint: string }[] = [
  { key: 'not_observed', label: 'Not observed', hint: 'No sign of it' },
  { key: 'possible', label: 'Possible', hint: 'Unconfirmed reports' },
  { key: 'observed', label: 'Observed', hint: 'Seen, single source' },
  { key: 'confirmed', label: 'Confirmed', hint: 'Seen and corroborated' },
]

export function statusLabel(s: IndicatorStatus): string {
  return INDICATOR_STATUSES.find((x) => x.key === s)?.label ?? s
}

export const WEIGHTS: { value: 1 | 2 | 3; label: string }[] = [
  { value: 1, label: 'Minor' },
  { value: 2, label: 'Significant' },
  { value: 3, label: 'Critical' },
]

export function weightLabel(w: number): string {
  return WEIGHTS.find((x) => x.value === w)?.label ?? String(w)
}

export function trendText(points: number): string {
  if (points === 0) return 'No change in 7 days'
  return `${points > 0 ? 'Up' : 'Down'} ${Math.abs(points)} point${Math.abs(points) === 1 ? '' : 's'} in 7 days`
}

export const REQUIREMENT_STATUSES: { key: RequirementStatus; label: string }[] = [
  { key: 'open', label: 'Open' },
  { key: 'partially_answered', label: 'Partially answered' },
  { key: 'answered', label: 'Answered' },
  { key: 'closed', label: 'Closed' },
]

export function requirementStatusLabel(s: RequirementStatus): string {
  return REQUIREMENT_STATUSES.find((x) => x.key === s)?.label ?? s
}

export const REDACTION_CATEGORIES: { key: string; label: string }[] = [
  { key: 'person', label: 'Names of people in the organization' },
  { key: 'email', label: 'E-mail addresses' },
  { key: 'phone', label: 'Phone numbers' },
  { key: 'coordinates', label: 'Coordinates' },
  { key: 'record_id', label: 'Record ids' },
]

/** Splits a comma- or newline-separated list of terms. */
export function parseTerms(raw: string): string[] {
  return [...new Set(raw.split(/[,\n]/).map((t) => t.trim()).filter(Boolean))].slice(0, 50)
}
