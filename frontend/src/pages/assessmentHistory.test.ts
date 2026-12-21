import { describe, expect, it } from 'vitest'
import type { Assessment, AssessmentRevision } from '../types/api'
import { compareAssessments, historyEntries, showValue } from './assessmentHistory'

const snap = (over: Record<string, unknown> = {}) => ({
  title: 'T', question: 'Q?', scope_description: null, scope_start: null, scope_end: null, summary: null,
  assumptions: [], information_gaps: [], confidence_level: null, confidence_rationale: null, status: 'draft', ...over,
})
const rev = (version: number, snapshot: Record<string, unknown>, change_note: string | null = null): AssessmentRevision =>
  ({ id: `r${version}`, assessment_id: 'a1', version, snapshot, changed_by_user_id: null, change_note, created_at: '2026-12-01T10:00:00Z' }) as AssessmentRevision

describe('historyEntries', () => {
  it('diffs each pre-update snapshot against the next one, and the last against the current state, newest first', () => {
    const current = { ...snap({ summary: 'Revised.', status: 'in_review', assumptions: ['A', 'B'] }), id: 'a1', version: 3 } as unknown as Assessment
    const entries = historyEntries(
      [rev(2, snap({ summary: 'First.', assumptions: ['A', 'B'] }), 'edit'), rev(1, snap())],
      current,
    )
    expect(entries.map((e) => [e.revision.version, e.toVersion])).toEqual([[2, 3], [1, 2]])
    expect(entries[0].changes.map((c) => [c.label, c.before, c.after])).toEqual([
      ['Summary', 'First.', 'Revised.'],
      ['Status', 'draft', 'in_review'],
    ])
    expect(entries[1].changes.map((c) => [c.label, c.before, c.after])).toEqual([
      ['Summary', '—', 'First.'],
      ['Assumptions', '—', 'A\nB'],
    ])
  })

  it('reports no field change for a revision that changed nothing written (a supersession)', () => {
    const current = { ...snap({ status: 'published' }), id: 'a1', version: 2 } as unknown as Assessment
    expect(historyEntries([rev(1, snap({ status: 'published' }), 'Superseded: new data')], current)[0].changes).toEqual([])
  })
})

describe('showValue', () => {
  it('shows empty values as a dash and lists one item per line', () => {
    expect(showValue(null)).toBe('—')
    expect(showValue('')).toBe('—')
    expect(showValue([])).toBe('—')
    expect(showValue(['x', 'y'])).toBe('x\ny')
    expect(showValue('moderate')).toBe('moderate')
  })
})

describe('compareAssessments', () => {
  it('lists the written differences, ignoring status', () => {
    const older = { ...snap({ summary: 'Routine.', confidence_level: 'moderate', status: 'published' }), id: 'a1', version: 4 } as unknown as Assessment
    const newer = { ...snap({ summary: 'Unscheduled visits.', confidence_level: 'moderate', status: 'draft', assumptions: ['Logs complete'] }), id: 'a2', version: 1 } as unknown as Assessment
    expect(compareAssessments(older, newer).map((c) => [c.label, c.before, c.after])).toEqual([
      ['Summary', 'Routine.', 'Unscheduled visits.'],
      ['Assumptions', '—', 'Logs complete'],
    ])
  })
})
