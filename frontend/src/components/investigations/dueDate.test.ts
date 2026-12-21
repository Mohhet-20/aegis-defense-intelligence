import { describe, expect, it } from 'vitest'
import { dueInfo } from './dueDate'

const TODAY = new Date(2026, 11, 14, 23, 30) // local 14 Dec 2026, late evening

describe('dueInfo', () => {
  it('reads relative to the local calendar day', () => {
    expect(dueInfo('2026-12-11', 'open', TODAY)).toEqual({ tone: 'overdue', text: 'Overdue by 3 days' })
    expect(dueInfo('2026-12-13', 'active', TODAY)).toEqual({ tone: 'overdue', text: 'Overdue by 1 day' })
    expect(dueInfo('2026-12-14', 'open', TODAY)).toEqual({ tone: 'soon', text: 'Due today' })
    expect(dueInfo('2026-12-15', 'open', TODAY)).toEqual({ tone: 'soon', text: 'Due in 1 day' })
    expect(dueInfo('2026-12-17', 'open', TODAY)?.text).toBe('Due in 3 days')
    expect(dueInfo('2026-12-25', 'open', TODAY)?.tone).toBe('later')
  })

  it('never calls a finished case overdue, and ignores missing dates', () => {
    expect(dueInfo('2026-01-01', 'closed', TODAY)?.tone).toBe('done')
    expect(dueInfo('2026-01-01', 'archived', TODAY)?.text).toMatch(/^Due /)
    expect(dueInfo(null, 'open', TODAY)).toBeNull()
    expect(dueInfo('garbage', 'open', TODAY)).toBeNull()
  })
})
