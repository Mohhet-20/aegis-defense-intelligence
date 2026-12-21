import type { HealthGrade } from '../../types/workspace'

export const GRADE_LABEL: Record<HealthGrade, string> = { healthy: 'Healthy', watch: 'Watch', at_risk: 'At risk' }

/** Text and ring colour per grade (status colours, always shown with the grade's word). */
export function gradeTone(grade: HealthGrade | null): { text: string; stroke: string } {
  switch (grade) {
    case 'healthy': return { text: 'text-status-good', stroke: 'stroke-status-good' }
    case 'watch': return { text: 'text-status-warning', stroke: 'stroke-status-warning' }
    case 'at_risk': return { text: 'text-status-critical', stroke: 'stroke-status-critical' }
    default: return { text: 'text-slate-400', stroke: 'stroke-charcoal-600' }
  }
}

/** stroke-dasharray for a ring of radius r showing `score` out of 100. */
export function ringDash(score: number | null, r: number): string {
  const c = 2 * Math.PI * r
  const filled = score == null ? 0 : (Math.max(0, Math.min(100, score)) / 100) * c
  return `${filled.toFixed(2)} ${c.toFixed(2)}`
}

export function caseTabLink(investigationId: string, tab: string): string {
  return `/investigations/${investigationId}${tab && tab !== 'overview' ? `?tab=${tab}` : ''}`
}

export function idleText(days: number | null): string {
  if (days == null) return 'No activity recorded'
  if (days === 0) return 'Active today'
  return days === 1 ? 'Idle 1 day' : `Idle ${days} days`
}
