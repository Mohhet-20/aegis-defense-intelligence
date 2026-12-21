import type { ChronologyCertainty, CollectionSource, CollectionStatus, JudgmentConfidence } from '../../types/workspace'

/** ICD 203 bands, as the server uses them: a boundary value belongs to the higher band. */
const BANDS: [string, number][] = [
  ['almost no chance', 1], ['very unlikely', 5], ['unlikely', 20], ['roughly even chance', 45],
  ['likely', 55], ['very likely', 80], ['almost certain', 95],
]

export function termFor(p: number): string {
  let out = BANDS[0][0]
  for (const [name, lo] of BANDS) if (p >= lo) out = name
  return out
}

export const CONFIDENCES: { key: JudgmentConfidence; label: string }[] = [
  { key: 'low', label: 'Low confidence' },
  { key: 'moderate', label: 'Moderate confidence' },
  { key: 'high', label: 'High confidence' },
]

/** Brier score in words: 0 perfect, 0.25 what always saying 50% earns. */
export function brierWords(b: number | null): string {
  if (b === null) return 'No resolved judgments yet'
  if (b <= 0.1) return 'Excellent'
  if (b <= 0.18) return 'Good'
  if (b < 0.25) return 'Better than a coin flip'
  return 'No better than always saying 50%'
}

export function overconfidenceWords(o: number | null): string {
  if (o === null) return 'Not enough leaning judgments'
  if (Math.abs(o) < 5) return 'Well calibrated'
  return o > 0 ? `Overconfident by ${o} points` : `Underconfident by ${Math.abs(o)} points`
}

export const CERTAINTIES: { key: ChronologyCertainty; label: string; tone: string }[] = [
  { key: 'confirmed', label: 'Confirmed', tone: 'border-status-good/60 text-status-good' },
  { key: 'reported', label: 'Reported', tone: 'border-accent-500/60 text-accent-400' },
  { key: 'inferred', label: 'Inferred', tone: 'border-status-warning/60 text-status-warning' },
]

export function certaintyMeta(c: ChronologyCertainty) {
  return CERTAINTIES.find((x) => x.key === c) ?? CERTAINTIES[1]
}

export function hoursText(h: number): string {
  if (h < 48) return `${h} hour${h === 1 ? '' : 's'}`
  const d = Math.round(h / 24)
  return `${d} days`
}

/** "2026-03-01 22:00" in UTC from an ISO timestamp. */
export function utcText(iso: string): string {
  return iso.replace('T', ' ').slice(0, 16)
}

/** A datetime-local value (taken as UTC) to an ISO string. */
export function localToIso(v: string): string {
  return v ? `${v}:00Z` : ''
}

export const SOURCES: { key: CollectionSource; label: string }[] = [
  { key: 'human', label: 'Human' },
  { key: 'signals', label: 'Signals' },
  { key: 'imagery', label: 'Imagery' },
  { key: 'open_source', label: 'Open source' },
  { key: 'sensor', label: 'Sensor' },
  { key: 'records', label: 'Records' },
  { key: 'partner', label: 'Partner' },
  { key: 'other', label: 'Other' },
]

export function sourceLabel(s: string): string {
  return SOURCES.find((x) => x.key === s)?.label ?? s
}

export const TASK_STATUSES: { key: CollectionStatus; label: string }[] = [
  { key: 'planned', label: 'Planned' },
  { key: 'tasked', label: 'Tasked' },
  { key: 'collecting', label: 'Collecting' },
  { key: 'reported', label: 'Reported' },
  { key: 'cancelled', label: 'Cancelled' },
]

export function taskStatusLabel(s: string): string {
  return TASK_STATUSES.find((x) => x.key === s)?.label ?? s
}
