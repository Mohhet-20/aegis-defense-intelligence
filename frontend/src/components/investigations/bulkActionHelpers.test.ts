import { describe, expect, it } from 'vitest'
import { describeBulkResult, toPayload } from './bulkActionHelpers'

describe('bulk action helpers', () => {
  it('builds one change per action', () => {
    expect(toPayload(['a'], 'priority', 'high')).toEqual({ investigation_ids: ['a'], priority: 'high' })
    expect(toPayload(['a'], 'assignee', '')).toEqual({ investigation_ids: ['a'], assigned_user_id: null })
    expect(toPayload(['a'], 'due', '')).toEqual({ investigation_ids: ['a'], due_date: null })
    expect(toPayload(['a'], 'due', '2030-01-01')).toEqual({ investigation_ids: ['a'], due_date: '2030-01-01' })
    expect(toPayload(['a'], 'add_tag', ' night ')).toEqual({ investigation_ids: ['a'], add_tags: ['night'] })
    expect(toPayload(['a'], 'remove_tag', '')).toBeNull()
  })

  it('says what was updated, unchanged and skipped, and why', () => {
    expect(describeBulkResult({ updated: ['a', 'b'], unchanged: [], skipped: [] })).toBe('Updated 2 investigations.')
    expect(describeBulkResult({
      updated: [], unchanged: ['c'],
      skipped: [{ id: 'x', reason: 'not_found' }, { id: 'y', reason: 'not_found' }, { id: 'z', reason: 'too_many_tags' }],
    })).toBe('Updated 0 investigations. 1 already had that. Skipped 3 (not found or not visible to you; would have more than 20 tags).')
  })
})
