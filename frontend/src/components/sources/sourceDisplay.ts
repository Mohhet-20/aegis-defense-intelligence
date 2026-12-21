import type { IntelSourceKind, IntelSourceStatus, SourceTrackRecord, TradecraftRating } from '../../types/workspace'

export const KINDS: { key: IntelSourceKind; label: string }[] = [
  { key: 'human', label: 'Human' },
  { key: 'technical', label: 'Technical' },
  { key: 'open_source', label: 'Open source' },
  { key: 'partner', label: 'Partner' },
  { key: 'document', label: 'Document' },
]
export const kindLabel = (k: string) => KINDS.find((x) => x.key === k)?.label ?? k

export const STATUSES: { key: IntelSourceStatus; label: string; tone: string }[] = [
  { key: 'active', label: 'Active', tone: 'border-status-good/60 text-status-good' },
  { key: 'under_review', label: 'Under review', tone: 'border-status-warning/60 text-status-warning' },
  { key: 'suspended', label: 'Suspended', tone: 'border-status-critical/60 text-status-critical' },
  { key: 'retired', label: 'Retired', tone: 'border-charcoal-600 text-slate-400' },
]
export const statusMeta = (s: string) => STATUSES.find((x) => x.key === s) ?? STATUSES[0]

export const RELIABILITY: { key: string; label: string }[] = [
  { key: 'A', label: 'A: Completely reliable' },
  { key: 'B', label: 'B: Usually reliable' },
  { key: 'C', label: 'C: Fairly reliable' },
  { key: 'D', label: 'D: Not usually reliable' },
  { key: 'E', label: 'E: Unreliable' },
  { key: 'F', label: 'F: Cannot be judged' },
]

export const CREDIBILITY_LABEL: Record<string, string> = {
  '1': 'Confirmed', '2': 'Probably true', '3': 'Possibly true', '4': 'Doubtful', '5': 'Improbable', '6': 'Cannot be judged',
}

/** What the track record says against the reliability the source is credited with. */
export function flagText(r: SourceTrackRecord, stated: string | null): string | null {
  if (r.flag === 'below_stated') return `Credited ${stated}, but only ${r.corroboration_rate}% of its graded reporting was corroborated.`
  if (r.flag === 'above_stated') return `Credited ${stated}, yet ${r.corroboration_rate}% of its graded reporting was corroborated: consider an upgrade.`
  return null
}

export const RATINGS: { key: TradecraftRating; label: string; short: string; tone: string }[] = [
  { key: 'meets', label: 'Meets', short: 'Meets', tone: 'text-status-good' },
  { key: 'partially', label: 'Partially meets', short: 'Partly', tone: 'text-status-warning' },
  { key: 'not_met', label: 'Does not meet', short: 'Not met', tone: 'text-status-critical' },
  { key: 'na', label: 'Not applicable', short: 'N/A', tone: 'text-slate-400' },
]
export const ratingMeta = (r: string) => RATINGS.find((x) => x.key === r) ?? RATINGS[3]
