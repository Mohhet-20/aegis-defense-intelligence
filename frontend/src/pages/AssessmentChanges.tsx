import { useState } from 'react'
import { api } from '../api/client'
import type { Assessment } from '../types/api'
import { compareAssessments, type FieldChange } from './assessmentHistory'

/** Before/after for each changed field; labelled in text, not only by colour. */
export function ChangeList({ changes }: { changes: FieldChange[] }) {
  return (
    <dl className="mt-2 space-y-2">
      {changes.map((c) => (
        <div key={c.field}>
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">{c.label}</dt>
          <dd className="mt-0.5 grid gap-1 sm:grid-cols-2">
            <div className="whitespace-pre-line rounded bg-status-critical/10 px-2 py-1 text-slate-300">
              <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">Before</span>
              {c.before}
            </div>
            <div className="whitespace-pre-line rounded bg-status-good/10 px-2 py-1 text-slate-200">
              <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">After</span>
              {c.after}
            </div>
          </dd>
        </div>
      ))}
    </dl>
  )
}

/** On an assessment that replaced another (or was replaced), what the written judgment changed
 *  between the two. Loaded when opened. */
export function SupersessionCompare({ assessment, otherId, otherIsNewer }: { assessment: Assessment; otherId: string; otherIsNewer: boolean }) {
  const [changes, setChanges] = useState<FieldChange[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  function load(open: boolean) {
    if (!open || changes || error) return
    api.assessments.get(otherId).then(
      (other) => setChanges(otherIsNewer ? compareAssessments(assessment, other) : compareAssessments(other, assessment)),
      (e: Error) => setError(e.message),
    )
  }

  return (
    <details className="rounded-md border border-charcoal-700 px-4 py-3" onToggle={(e) => load(e.currentTarget.open)}>
      <summary className="cursor-pointer text-sm font-semibold text-slate-200">
        {otherIsNewer ? 'Compare with the replacement' : 'What changed from the assessment it replaces'}
      </summary>
      {error && <p className="mt-2 text-sm text-status-critical">{error}</p>}
      {!changes && !error && <p className="mt-2 text-sm text-slate-400">Loading…</p>}
      {changes && changes.length === 0 && <p className="mt-2 text-sm text-slate-400">The written assessment is the same in both.</p>}
      {changes && changes.length > 0 && (
        <>
          <p className="mt-2 text-xs text-slate-400">
            Before: {otherIsNewer ? 'this assessment' : 'the assessment it replaces'}. After: {otherIsNewer ? 'its replacement, as it stands now' : 'this one'}.
          </p>
          <ChangeList changes={changes} />
        </>
      )}
    </details>
  )
}
