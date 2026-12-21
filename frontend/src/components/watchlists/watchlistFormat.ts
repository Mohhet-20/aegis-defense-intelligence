import type { Watchlist } from '../../types/api'

export const PRIORITIES = ['critical', 'urgent', 'high', 'medium', 'normal', 'low'] as const

export function describeConditions(w: Pick<Watchlist, 'keywords' | 'priorities' | 'event_types' | 'source_id'>, sourceName?: string): string[] {
  const parts: string[] = []
  if (w.keywords) parts.push(`mentions “${w.keywords}”`)
  if (w.priorities.length) parts.push(`priority ${w.priorities.join(' or ')}`)
  if (w.event_types.length) parts.push(`type ${w.event_types.join(' or ')}`)
  if (w.source_id) parts.push(`from ${sourceName ?? 'one source'}`)
  return parts
}
