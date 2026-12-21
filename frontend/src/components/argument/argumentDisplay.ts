import type { ArgumentKind } from '../../types/workspace'

export const KIND_META: Record<ArgumentKind, { label: string; border: string; badge: string }> = {
  claim: { label: 'Claim', border: 'border-accent-500', badge: 'bg-accent-600 text-white' },
  reason: { label: 'Reason', border: 'border-status-good/70', badge: 'bg-status-good/20 text-status-good' },
  objection: { label: 'Objection', border: 'border-status-critical/70', badge: 'bg-status-critical/20 text-status-critical' },
  rebuttal: { label: 'Rebuttal', border: 'border-status-warning/70', badge: 'bg-status-warning/20 text-status-warning' },
  evidence: { label: 'Evidence', border: 'border-charcoal-500', badge: 'bg-charcoal-600 text-slate-200' },
}

/** What can be added under a node of each kind. */
export const CHILDREN: Record<ArgumentKind, ArgumentKind[]> = {
  claim: ['reason', 'objection'],
  reason: ['reason', 'objection', 'evidence'],
  objection: ['rebuttal', 'evidence'],
  rebuttal: ['objection', 'evidence'],
  evidence: [],
}

export const VERDICT: Record<string, { label: string; tone: string }> = {
  supported: { label: 'Supported', tone: 'border-status-good/60 text-status-good' },
  contested: { label: 'Contested', tone: 'border-status-warning/60 text-status-warning' },
  challenged: { label: 'Challenged', tone: 'border-status-critical/60 text-status-critical' },
  unsupported: { label: 'Unsupported', tone: 'border-charcoal-500 text-slate-300' },
}

export const STRENGTH = ['Weak', 'Moderate', 'Strong'] as const

/** Hour label, 24-hour clock: 0 → "00", 13 → "13". */
export const hh = (h: number) => String(h).padStart(2, '0')
