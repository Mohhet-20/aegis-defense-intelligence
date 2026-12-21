import { useEffect, useState } from 'react'
import { governanceApi } from '../../api/governance'
import type { ReviewPolicy } from '../../types/api'
import { Button, Card, ErrorState, Spinner } from '../ui/Primitives'

/** Separation of duties for assessments. Enforced by the server; this panel only edits it. */
export function ReviewPolicyPanel() {
  const [policy, setPolicy] = useState<ReviewPolicy | null>(null)
  const [twoPerson, setTwoPerson] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    governanceApi.reviewPolicy().then(
      (p) => {
        setPolicy(p)
        setTwoPerson(p.assessment_publish_requires_second_person)
      },
      (e) => setError((e as Error).message),
    )
  }, [])

  if (!policy) return error ? <ErrorState message={error} /> : <Spinner />

  async function save() {
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      const next = await governanceApi.updateReviewPolicy({ assessment_publish_requires_second_person: twoPerson })
      setPolicy(next)
      setSaved(next.assessment_publish_requires_second_person ? 'Saved. Authors can no longer publish their own assessments.' : 'Saved. Authors can publish their own assessments again.')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="max-w-3xl">
      <h2 className="mb-1 text-sm font-semibold text-slate-200">Assessment publishing</h2>
      <p className="mb-4 text-sm text-slate-400">
        Separation of duties: when this is on, the person who wrote an assessment cannot move it from review to published. A second
        analyst, investigator or administrator has to publish it, and the audit log records who did. It applies to everyone, administrators
        included, from the next publish attempt.
      </p>
      <label className="flex items-start gap-3 text-sm text-slate-200">
        <input
          type="checkbox"
          className="mt-0.5 h-4 w-4"
          checked={twoPerson}
          onChange={(e) => {
            setSaved(null)
            setTwoPerson(e.target.checked)
          }}
        />
        <span>
          Require a second person to publish an assessment
          <span className="block text-xs text-slate-400">Assessments already published are not affected.</span>
        </span>
      </label>
      {error && <div className="mt-3"><ErrorState message={error} /></div>}
      {saved && <p role="status" className="mt-3 text-sm text-status-good">{saved}</p>}
      <div className="mt-4">
        <Button onClick={save} disabled={busy || twoPerson === policy.assessment_publish_requires_second_person}>
          {busy ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </Card>
  )
}
