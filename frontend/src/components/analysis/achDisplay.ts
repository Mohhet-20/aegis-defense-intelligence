import type { AchRating, AchWeight, AssumptionStatus } from '../../types/workspace'

/** Heuer's ACH ratings, in the order they are offered. */
export const RATINGS: { value: AchRating; label: string }[] = [
  { value: 'CC', label: 'Very consistent' },
  { value: 'C', label: 'Consistent' },
  { value: 'N', label: 'Neutral' },
  { value: 'I', label: 'Inconsistent' },
  { value: 'II', label: 'Very inconsistent' },
  { value: 'NA', label: 'Not applicable' },
]

export const WEIGHTS: { value: AchWeight; label: string }[] = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
]

export function ratingLabel(r: AchRating | undefined | null): string {
  return RATINGS.find((x) => x.value === r)?.label ?? 'Not rated'
}

/** Cell tint: evidence against a hypothesis is what ACH weighs, so inconsistency is the loud colour. */
export function ratingTone(r: AchRating | undefined | null): string {
  switch (r) {
    case 'II': return 'bg-status-critical/25'
    case 'I': return 'bg-status-critical/10'
    case 'C': return 'bg-status-good/10'
    case 'CC': return 'bg-status-good/20'
    default: return ''
  }
}

export const ASSUMPTION_STATUSES: { value: AssumptionStatus; label: string; hint: string }[] = [
  { value: 'untested', label: 'Untested', hint: 'Nobody has checked it yet' },
  { value: 'supported', label: 'Supported', hint: 'Evidence backs it' },
  { value: 'caveated', label: 'Caveated', hint: 'Holds only under conditions' },
  { value: 'unsupported', label: 'Unsupported', hint: 'Evidence does not back it' },
]

export function assumptionTone(s: AssumptionStatus): string {
  return {
    untested: 'border-status-warning/60 text-status-warning',
    supported: 'border-status-good/60 text-status-good',
    caveated: 'border-status-serious/60 text-status-serious',
    unsupported: 'border-status-critical/60 text-status-critical',
  }[s]
}

/** Admiralty (NATO STANAG 2511) grading scales. */
export const RELIABILITY: { value: string; label: string }[] = [
  { value: 'A', label: 'Completely reliable' },
  { value: 'B', label: 'Usually reliable' },
  { value: 'C', label: 'Fairly reliable' },
  { value: 'D', label: 'Not usually reliable' },
  { value: 'E', label: 'Unreliable' },
  { value: 'F', label: 'Reliability cannot be judged' },
]
export const CREDIBILITY: { value: string; label: string }[] = [
  { value: '1', label: 'Confirmed by other sources' },
  { value: '2', label: 'Probably true' },
  { value: '3', label: 'Possibly true' },
  { value: '4', label: 'Doubtful' },
  { value: '5', label: 'Improbable' },
  { value: '6', label: 'Truth cannot be judged' },
]

export function gradeText(reliability?: string | null, credibility?: string | null): string | null {
  if (!reliability && !credibility) return null
  return `${reliability || '?'}${credibility || '?'}`
}

/** Bar width (percent) of a score relative to the largest in the set; 0 stays empty. */
export function barWidth(value: number, max: number): number {
  if (max <= 0 || value <= 0) return 0
  return Math.max(4, Math.round((value / max) * 100))
}
