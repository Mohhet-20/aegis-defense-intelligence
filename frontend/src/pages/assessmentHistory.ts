import type { Assessment, AssessmentRevision } from '../types/api'

// The fields an assessment revision snapshots (backend assessment_service._TRACKED_FIELDS), in
// reading order, with the label shown in the history.
export const TRACKED_FIELDS: [string, string][] = [
  ['title', 'Title'],
  ['question', 'Question'],
  ['scope_description', 'Scope'],
  ['scope_start', 'Scope start'],
  ['scope_end', 'Scope end'],
  ['summary', 'Summary'],
  ['assumptions', 'Assumptions'],
  ['information_gaps', 'Information gaps'],
  ['confidence_level', 'Confidence'],
  ['confidence_rationale', 'Confidence rationale'],
  ['status', 'Status'],
]

export type FieldChange = { field: string; label: string; before: string; after: string }
export type HistoryEntry = {
  revision: AssessmentRevision
  /** The version this change produced. */
  toVersion: number
  changes: FieldChange[]
}

/** Text for one snapshot value: lists one item per line, empty values as an em dash. */
export function showValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (Array.isArray(value)) return value.length ? value.map(String).join('\n') : '—'
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    const d = new Date(value)
    if (!Number.isNaN(d.getTime())) return d.toLocaleString()
  }
  return String(value)
}

function snapshotOf(a: Assessment): Record<string, unknown> {
  const rec = a as unknown as Record<string, unknown>
  return Object.fromEntries(TRACKED_FIELDS.map(([f]) => [f, rec[f]]))
}

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)

/** Each revision stores the state BEFORE an update; the state after it is the next revision's
 *  snapshot, or the assessment as it is now for the latest one. Newest first. A revision whose
 *  only change was to untracked data (for example a supersession) lists no field changes. */
export function historyEntries(revisions: AssessmentRevision[], current: Assessment): HistoryEntry[] {
  const sorted = [...revisions].sort((a, b) => a.version - b.version)
  return sorted
    .map((rev, i) => {
      const before = rev.snapshot
      const after = i + 1 < sorted.length ? sorted[i + 1].snapshot : snapshotOf(current)
      const changes = TRACKED_FIELDS.filter(([f]) => !same(before[f], after[f])).map(([field, label]) => ({
        field,
        label,
        before: showValue(before[field]),
        after: showValue(after[field]),
      }))
      return { revision: rev, toVersion: i + 1 < sorted.length ? sorted[i + 1].version : current.version, changes }
    })
    .reverse()
}

/** Field-by-field differences between an assessment and the one that replaced it (status and the
 *  bookkeeping fields left out: the replacement always starts as a new draft). */
export function compareAssessments(older: Assessment, newer: Assessment): FieldChange[] {
  const a = snapshotOf(older)
  const b = snapshotOf(newer)
  return TRACKED_FIELDS.filter(([f]) => f !== 'status' && !same(a[f], b[f])).map(([field, label]) => ({
    field,
    label,
    before: showValue(a[field]),
    after: showValue(b[field]),
  }))
}
