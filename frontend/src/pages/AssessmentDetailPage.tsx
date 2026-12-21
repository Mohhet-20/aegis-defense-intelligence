import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError } from '../api/client'
import { governanceApi } from '../api/governance'
import { useAuth } from '../context/auth'
import type { Assessment, AssessmentEvidenceLink, AssessmentRevision } from '../types/api'
import { AssessmentAdvisoryPanel } from '../components/analytics/AssessmentAdvisoryPanel'
import { ChangeList, SupersessionCompare } from './AssessmentChanges'
import { historyEntries } from './assessmentHistory'
import { Button, Card, ErrorState, Field, PageHeader, Spinner, StatusPill, inputClass } from '../components/ui/Primitives'

const CONFIDENCE_LEVELS = ['low', 'moderate', 'high']
// Mirrors assessment_service.ALLOWED_STATUS_TRANSITIONS (the server enforces it; this only hides
// buttons that would be refused).
const NEXT_STATUSES: Record<string, { status: string; label: string }[]> = {
  draft: [{ status: 'in_review', label: 'Send for review' }],
  in_review: [
    { status: 'published', label: 'Publish' },
    { status: 'draft', label: 'Back to draft' },
  ],
  published: [{ status: 'archived', label: 'Archive' }],
  archived: [],
}
const SUPERSEDABLE = ['published', 'archived']

export function AssessmentDetailPage() {
  const { assessmentId } = useParams<{ assessmentId: string }>()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [assessment, setAssessment] = useState<Assessment | null>(null)
  const [links, setLinks] = useState<AssessmentEvidenceLink[] | null>(null)
  const [revisions, setRevisions] = useState<AssessmentRevision[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const [summary, setSummary] = useState('')
  const [assumptionsText, setAssumptionsText] = useState('')
  const [gapsText, setGapsText] = useState('')
  const [confidenceLevel, setConfidenceLevel] = useState('')
  const [confidenceRationale, setConfidenceRationale] = useState('')
  const [editing, setEditing] = useState(false)

  const [linkRole, setLinkRole] = useState('supporting')
  const [linkEventId, setLinkEventId] = useState('')
  const [linkNote, setLinkNote] = useState('')
  const [superseding, setSuperseding] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [twoPerson, setTwoPerson] = useState(false)

  const canManage = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'

  function load() {
    if (!assessmentId) return
    api.assessments
      .get(assessmentId)
      .then((a) => {
        setAssessment(a)
        setSummary(a.summary ?? '')
        setAssumptionsText(a.assumptions.join('\n'))
        setGapsText(a.information_gaps.join('\n'))
        setConfidenceLevel(a.confidence_level ?? '')
        setConfidenceRationale(a.confidence_rationale ?? '')
        setError(null)
      })
      .catch((e) => setError(e.message))
    api.assessments.listEvidenceLinks(assessmentId).then(setLinks).catch(() => setLinks([]))
    api.assessments.revisions(assessmentId).then(setRevisions).catch(() => setRevisions([]))
  }

  useEffect(load, [assessmentId])
  useEffect(() => {
    governanceApi.reviewPolicy().then((p) => setTwoPerson(p.assessment_publish_requires_second_person), () => setTwoPerson(false))
  }, [])

  async function saveContent(e: FormEvent) {
    e.preventDefault()
    if (!assessmentId) return
    setActionError(null)
    try {
      await api.assessments.update(assessmentId, {
        summary: summary || null,
        assumptions: assumptionsText.split('\n').map((s) => s.trim()).filter(Boolean),
        information_gaps: gapsText.split('\n').map((s) => s.trim()).filter(Boolean),
        confidence_level: confidenceLevel || null,
        confidence_rationale: confidenceRationale || null,
        change_note: 'Updated analysis content.',
      })
      setEditing(false)
      load()
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Could not save changes.')
    }
  }

  async function transition(status: string) {
    if (!assessmentId) return
    setActionError(null)
    try {
      await api.assessments.update(assessmentId, { status, change_note: `Status changed to ${status.replace('_', ' ')}` })
      load()
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : `Could not move to ${status}.`)
    }
  }

  async function addLink(e: FormEvent) {
    e.preventDefault()
    if (!assessmentId) return
    setActionError(null)
    try {
      await api.assessments.linkEvidence(assessmentId, { role: linkRole, event_id: linkEventId, note: linkNote || undefined })
      setLinkEventId('')
      setLinkNote('')
      load()
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Could not link evidence.')
    }
  }

  async function supersede(e: FormEvent) {
    e.preventDefault()
    if (!assessmentId) return
    setActionError(null)
    setBusy(true)
    try {
      const next = await api.assessments.supersede(assessmentId, reason)
      setSuperseding(false)
      setReason('')
      navigate(`/fusion/assessments/${next.id}`)
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Could not supersede this assessment.')
    } finally {
      setBusy(false)
    }
  }

  if (error) return <ErrorState message={error} />
  if (!assessment) return <Spinner />

  const supporting = links?.filter((l) => l.role === 'supporting') ?? []
  const contradicting = links?.filter((l) => l.role === 'contradicting') ?? []
  const replacedBy = assessment.superseded_by_assessment_id
  const editable = canManage && !replacedBy
  // Separation of duties (organization review policy): the author cannot publish their own work.
  const authorMayNotPublish = twoPerson && !!user && assessment.author_user_id === user.id
  const nextStatuses = (NEXT_STATUSES[assessment.status] ?? []).filter((s) => !(s.status === 'published' && authorMayNotPublish))

  return (
    <div>
      <PageHeader
        title={assessment.title}
        description={
          <>
            <Link to="/fusion/assessments" className="text-accent-400 hover:underline">
              Assessment Workspace
            </Link>{' '}
            / {assessment.id} · version {assessment.version}
          </>
        }
        actions={<StatusPill status={assessment.status} />}
      />

      {replacedBy && (
        <div role="note" className="mb-4 rounded-md border border-status-warning/40 bg-status-warning/10 px-4 py-3 text-sm text-slate-200">
          <strong className="font-semibold">Superseded.</strong> A newer assessment replaces this one; it is kept as it was for the record and
          only its status can still change.{' '}
          <Link to={`/fusion/assessments/${replacedBy}`} className="font-medium text-accent-400 underline-offset-4 hover:underline">
            Open the replacement
          </Link>
        </div>
      )}
      {assessment.supersedes_assessment_id && (
        <p className="mb-4 text-sm text-slate-400">
          Replaces an earlier assessment:{' '}
          <Link to={`/fusion/assessments/${assessment.supersedes_assessment_id}`} className="text-accent-400 underline-offset-4 hover:underline">
            open the version it supersedes
          </Link>
          .
        </p>
      )}
      {actionError && <ErrorState message={actionError} />}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Question</h2>
          <p className="text-sm text-slate-300">{assessment.question}</p>
        </Card>

        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-200">Status</h2>
          <div className="mb-3 flex gap-2">
            <StatusPill status={assessment.status} />
            {assessment.confidence_level && <StatusPill status={assessment.confidence_level} />}
          </div>
          {canManage && nextStatuses.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {nextStatuses.map((s) => (
                <Button key={s.status} variant="secondary" onClick={() => transition(s.status)}>
                  {s.label}
                </Button>
              ))}
            </div>
          )}
          {canManage && authorMayNotPublish && assessment.status === 'in_review' && (
            <p className="mt-2 text-xs text-slate-300">
              Your organization requires a second person to publish: someone other than you, the author, has to publish this assessment.
            </p>
          )}
          {canManage && SUPERSEDABLE.includes(assessment.status) && !replacedBy && !superseding && (
            <div className="mt-3">
              <Button variant="secondary" onClick={() => setSuperseding(true)}>
                Supersede with a new draft
              </Button>
            </div>
          )}
          {superseding && (
            <form onSubmit={supersede} className="mt-3 space-y-3" aria-label="Supersede this assessment">
              <p className="text-xs text-slate-400">
                Starts a new draft copied from this assessment, with the same evidence links, to revise and take through review. This one stays
                as published, marked as superseded.
              </p>
              <Field label="Why is it being replaced?">
                <textarea className={inputClass} rows={2} maxLength={480} required value={reason} onChange={(e) => setReason(e.target.value)} />
              </Field>
              <div className="flex gap-2">
                <Button type="submit" disabled={busy || reason.trim().length < 3}>
                  {busy ? 'Creating…' : 'Create the new draft'}
                </Button>
                <Button variant="secondary" onClick={() => setSuperseding(false)}>Cancel</Button>
              </div>
            </form>
          )}
          <p className="mt-2 text-xs text-slate-500">
            The server enforces the order draft → in review → published → archived; nothing returns to draft once published. To revise a
            published judgment, supersede it.
          </p>
        </Card>

        <Card className="md:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Analysis</h2>
            {editable && !editing && <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}
          </div>

          {!editing && (
            <>
              <p className="mb-3 text-sm text-slate-300">{assessment.summary ?? 'No summary written yet.'}</p>
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Assumptions</h3>
                  {assessment.assumptions.length === 0 ? (
                    <p className="text-xs text-slate-500">None stated.</p>
                  ) : (
                    <ul className="list-inside list-disc text-sm text-slate-300">
                      {assessment.assumptions.map((a, i) => <li key={i}>{a}</li>)}
                    </ul>
                  )}
                </div>
                <div>
                  <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Information gaps</h3>
                  {assessment.information_gaps.length === 0 ? (
                    <p className="text-xs text-slate-500">None stated.</p>
                  ) : (
                    <ul className="list-inside list-disc text-sm text-slate-300">
                      {assessment.information_gaps.map((g, i) => <li key={i}>{g}</li>)}
                    </ul>
                  )}
                </div>
              </div>
              <h3 className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Confidence rationale</h3>
              <p className="text-sm text-slate-300">{assessment.confidence_rationale ?? 'Not stated -- confidence is never inferred automatically.'}</p>
            </>
          )}

          {editing && (
            <form onSubmit={saveContent} className="space-y-3">
              <Field label="Summary">
                <textarea className={inputClass} rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} />
              </Field>
              <Field label="Assumptions (one per line)">
                <textarea className={inputClass} rows={3} value={assumptionsText} onChange={(e) => setAssumptionsText(e.target.value)} />
              </Field>
              <Field label="Information gaps (one per line)">
                <textarea className={inputClass} rows={3} value={gapsText} onChange={(e) => setGapsText(e.target.value)} />
              </Field>
              <Field label="Confidence level (qualitative only -- never a fabricated number)">
                <select className={inputClass} value={confidenceLevel} onChange={(e) => setConfidenceLevel(e.target.value)}>
                  <option value="">not set</option>
                  {CONFIDENCE_LEVELS.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Confidence rationale">
                <textarea className={inputClass} rows={2} value={confidenceRationale} onChange={(e) => setConfidenceRationale(e.target.value)} />
              </Field>
              <div className="flex gap-2">
                <Button type="submit">Save</Button>
                <Button variant="secondary" onClick={() => setEditing(false)}>Cancel</Button>
              </div>
            </form>
          )}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Supporting evidence</h2>
          {supporting.length === 0 ? (
            <p className="text-sm text-slate-500">None linked.</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {supporting.map((l) => (
                <li key={l.id}>
                  {l.event_id ? (
                    <Link to={`/events/${l.event_id}`} className="font-mono text-xs text-accent-400 hover:underline">
                      event:{l.event_id.slice(0, 8)}
                    </Link>
                  ) : (
                    <span className="font-mono text-xs text-slate-400">evidence:{l.evidence_id?.slice(0, 8)}</span>
                  )}
                  {l.note && <span className="ml-2 text-xs text-slate-500">{l.note}</span>}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Contradicting evidence</h2>
          {contradicting.length === 0 ? (
            <p className="text-sm text-slate-500">None linked.</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {contradicting.map((l) => (
                <li key={l.id}>
                  {l.event_id ? (
                    <Link to={`/events/${l.event_id}`} className="font-mono text-xs text-accent-400 hover:underline">
                      event:{l.event_id.slice(0, 8)}
                    </Link>
                  ) : (
                    <span className="font-mono text-xs text-slate-400">evidence:{l.evidence_id?.slice(0, 8)}</span>
                  )}
                  {l.note && <span className="ml-2 text-xs text-slate-500">{l.note}</span>}
                </li>
              ))}
            </ul>
          )}
        </Card>

        {editable && (
          <Card className="md:col-span-2">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Link evidence</h2>
            <form onSubmit={addLink} className="flex flex-wrap items-end gap-3">
              <Field label="Role">
                <select className={inputClass} value={linkRole} onChange={(e) => setLinkRole(e.target.value)}>
                  <option value="supporting">supporting</option>
                  <option value="contradicting">contradicting</option>
                </select>
              </Field>
              <Field label="Event ID">
                <input className={inputClass} value={linkEventId} onChange={(e) => setLinkEventId(e.target.value)} required placeholder="event id this links to" />
              </Field>
              <Field label="Note (optional)">
                <input className={inputClass} value={linkNote} onChange={(e) => setLinkNote(e.target.value)} />
              </Field>
              <Button type="submit">Link</Button>
            </form>
          </Card>
        )}

        {(replacedBy || assessment.supersedes_assessment_id) && (
          <div className="md:col-span-2">
            <SupersessionCompare
              key={assessment.id}
              assessment={assessment}
              otherId={(replacedBy ?? assessment.supersedes_assessment_id) as string}
              otherIsNewer={!!replacedBy}
            />
          </div>
        )}

        <div className="md:col-span-2">
          <AssessmentAdvisoryPanel assessmentId={assessment.id} assessmentVersion={assessment.version} />
        </div>

        <Card className="md:col-span-2">
          <h2 className="mb-1 text-sm font-semibold text-slate-200">Version history</h2>
          <p className="mb-3 text-xs text-slate-500">Newest first. Every change keeps the earlier version; nothing is overwritten.</p>
          {revisions === null && <Spinner />}
          {revisions && revisions.length === 0 && <p className="text-sm text-slate-500">No changes yet: this is the first version.</p>}
          {revisions && revisions.length > 0 && (
            <ol aria-label="Version history" className="space-y-3">
              {historyEntries(revisions, assessment).map(({ revision: r, toVersion, changes }) => (
                <li key={r.id} className="rounded-md border border-charcoal-700 px-3 py-2.5 text-sm">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium text-slate-200">
                      Version {r.version} → {toVersion}
                    </span>
                    <span className="text-xs text-slate-500">{new Date(r.created_at).toLocaleString()}</span>
                  </div>
                  {r.change_note && <p className="mt-0.5 text-xs text-slate-400">{r.change_note}</p>}
                  {changes.length > 0 ? (
                    <ChangeList changes={changes} />
                  ) : (
                    <p className="mt-1 text-xs text-slate-500">No change to the written assessment.</p>
                  )}
                  <details className="mt-2">
                    <summary className="cursor-pointer text-xs text-slate-500 hover:text-slate-300">Version {r.version} as saved</summary>
                    <pre tabIndex={0} className="mt-1 overflow-x-auto rounded-md bg-navy-950 p-2 text-xs text-slate-400">{JSON.stringify(r.snapshot, null, 2)}</pre>
                  </details>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </div>
  )
}
