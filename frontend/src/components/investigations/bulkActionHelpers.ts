import type { InvestigationBulkResult, InvestigationBulkUpdate } from '../../types/workspace'

export type Action = 'priority' | 'assignee' | 'due' | 'add_tag' | 'remove_tag'

export const ACTIONS: { key: Action; label: string }[] = [
  { key: 'priority', label: 'Set priority' },
  { key: 'assignee', label: 'Assign to' },
  { key: 'due', label: 'Set due date' },
  { key: 'add_tag', label: 'Add tag' },
  { key: 'remove_tag', label: 'Remove tag' },
]

const REASONS: Record<string, string> = {
  not_found: 'not found or not visible to you',
  archived: 'archived',
  too_many_tags: 'would have more than 20 tags',
}

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** "Updated 3 investigations. 1 already had that. Skipped 1 (archived)." */
export function describeBulkResult(r: InvestigationBulkResult): string {
  const parts = [`Updated ${plural(r.updated.length, 'investigation', 'investigations')}.`]
  if (r.unchanged.length) parts.push(`${r.unchanged.length} already had that.`)
  if (r.skipped.length) {
    const why = [...new Set(r.skipped.map((s) => REASONS[s.reason] ?? s.reason))].join('; ')
    parts.push(`Skipped ${r.skipped.length} (${why}).`)
  }
  return parts.join(' ')
}

export function toPayload(ids: string[], action: Action, value: string): InvestigationBulkUpdate | null {
  const v = value.trim()
  switch (action) {
    case 'priority':
      return v ? { investigation_ids: ids, priority: v } : null
    case 'assignee':
      return { investigation_ids: ids, assigned_user_id: v || null }
    case 'due':
      return { investigation_ids: ids, due_date: v || null }
    case 'add_tag':
      return v ? { investigation_ids: ids, add_tags: [v] } : null
    case 'remove_tag':
      return v ? { investigation_ids: ids, remove_tags: [v] } : null
  }
}
