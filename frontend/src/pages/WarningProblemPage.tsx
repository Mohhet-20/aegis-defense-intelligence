import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../components/investigations/useLoad'
import { LevelMeter } from '../components/intel/LevelMeter'
import { INDICATOR_STATUSES, WEIGHTS, statusLabel, trendText, weightLabel } from '../components/intel/warningDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'
import type { IndicatorStatus, WarningIndicator, WarningProblemDetail } from '../types/workspace'

function WeightDots({ weight }: { weight: number }) {
  return (
    <span className="inline-flex items-center gap-0.5" title={`${weightLabel(weight)} indicator`}>
      {[1, 2, 3].map((n) => <span key={n} aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${n <= weight ? 'bg-slate-200' : 'bg-charcoal-600'}`} />)}
      <span className="ml-1 text-[11px] text-slate-400">{weightLabel(weight)}</span>
    </span>
  )
}

function IndicatorCard({ ind, editable, onStatus, onDelete }: {
  ind: WarningIndicator; editable: boolean
  onStatus: (status: IndicatorStatus, note: string) => Promise<boolean>; onDelete: () => void
}) {
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState<IndicatorStatus>(ind.status)
  const [note, setNote] = useState('')
  async function save(e: FormEvent) {
    e.preventDefault()
    if (await onStatus(status, note.trim())) { setOpen(false); setNote('') }
  }
  return (
    <li className="rounded-md border border-charcoal-700 bg-charcoal-900/40 p-3">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-medium text-slate-100">{ind.title}</h3>
        <WeightDots weight={ind.weight} />
      </div>
      {ind.description && <p className="mt-0.5 text-xs text-slate-400">{ind.description}</p>}
      {ind.investigation_id && <p className="mt-1 text-xs"><Link to={`/investigations/${ind.investigation_id}`} className="text-accent-400 hover:underline">{ind.investigation_title}</Link></p>}
      {ind.investigation_hidden && <p className="mt-1 text-xs text-slate-400">Linked to a restricted case.</p>}
      {ind.changed_at && <p className="mt-1 text-[11px] text-slate-400">Changed {fmtTime(ind.changed_at).slice(0, 16)}{ind.changed_by ? ` by ${ind.changed_by}` : ''}</p>}
      {editable && !open && (
        <div className="mt-1 flex gap-3">
          <button type="button" aria-label={`Update ${ind.title}`} className="min-h-6 text-xs text-accent-400 hover:underline" onClick={() => setOpen(true)}>Update</button>
          <button type="button" aria-label={`Remove ${ind.title}`} className="min-h-6 text-xs text-status-critical hover:underline" onClick={onDelete}>Remove</button>
        </div>
      )}
      {open && (
        <form onSubmit={save} aria-label={`Update ${ind.title}`} className="mt-2 space-y-2">
          <Field label="Status">
            <select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value as IndicatorStatus)}>
              {INDICATOR_STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}: {s.hint}</option>)}
            </select>
          </Field>
          <Field label="What changed (optional)"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} /></Field>
          <div className="flex gap-2"><Button type="submit" disabled={status === ind.status}>Record</Button><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button></div>
        </form>
      )}
    </li>
  )
}

/** One warning problem: its indicators on a board by status, the level they produce, and every change. */
export function WarningProblemPage() {
  const { problemId = '' } = useParams<{ problemId: string }>()
  const navigate = useNavigate()
  const { user } = useAuth()
  const editable = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const loaded = useLoad(() => api.intel.problem(problemId), [problemId])
  const [latest, setLatest] = useState<WarningProblemDetail | null>(null)
  const p = latest && latest.id === problemId ? latest : loaded.data
  const [error, setError] = useState<string | null>(null)
  const [status, setStatusMsg] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [weight, setWeight] = useState(2)
  const [description, setDescription] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  async function run(fn: () => Promise<WarningProblemDetail>, done: string) {
    setError(null)
    try {
      setLatest(await fn())
      setStatusMsg(done)
      return true
    } catch (err) {
      setError(errorText(err, 'The change was not saved.'))
      return false
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    if (await run(() => api.intel.addIndicator(problemId, { title: title.trim(), description: description.trim(), weight }), `Indicator “${title.trim()}” added.`)) {
      setTitle(''); setDescription(''); setWeight(2)
    }
  }

  async function removeProblem() {
    try {
      await api.intel.deleteProblem(problemId)
      navigate('/warnings')
    } catch (err) {
      setError(errorText(err, 'Could not delete the warning problem.'))
    }
  }

  return (
    <div>
      <LoadState loading={loaded.loading && !p} error={loaded.error}>
        {p && (
          <>
            <PageHeader
              title={p.title}
              description={<><Link to="/warnings" className="text-accent-400 hover:underline">Indicators & warnings</Link>{p.description ? ` / ${p.description}` : ''}</>}
            />
            {error && <p role="alert" className="mb-3 text-sm text-status-critical">{error}</p>}
            <p role="status" className="sr-only">{status}</p>
            <Card className="mb-4">
              <div className="grid gap-4 md:grid-cols-[2fr_1fr]">
                <div>
                  <LevelMeter level={p.level} percent={p.percent} />
                  <p className="mt-2 text-xs text-slate-400">{trendText(p.trend)}. Minor indicators count once, significant twice, critical three times; “possible” counts half. A confirmed critical indicator means at least High.</p>
                </div>
                <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
                  {INDICATOR_STATUSES.map((s) => <div key={s.key} className="contents"><dt className="text-slate-400">{s.label}</dt><dd className="text-right font-mono text-slate-100">{p.counts[s.key] ?? 0}</dd></div>)}
                </dl>
              </div>
            </Card>

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              {INDICATOR_STATUSES.map((s) => {
                const items = p.indicators.filter((i) => i.status === s.key)
                return (
                  <section key={s.key} aria-label={s.label} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 p-3">
                    <h2 className="mb-2 flex items-baseline justify-between text-sm font-semibold text-slate-200">
                      {s.label}<span className="text-xs font-normal text-slate-400">{items.length}</span>
                    </h2>
                    {items.length === 0 ? <p className="text-xs text-slate-500">None</p> : (
                      <ul className="space-y-2">
                        {items.map((i) => (
                          <IndicatorCard key={`${i.id}:${i.status}`} ind={i} editable={editable}
                            onStatus={(st, note) => run(() => api.intel.setIndicatorStatus(problemId, i.id, { status: st, note }), `${i.title}: ${statusLabel(st)}.`)}
                            onDelete={() => run(() => api.intel.deleteIndicator(problemId, i.id), `${i.title} removed.`)} />
                        ))}
                      </ul>
                    )}
                  </section>
                )
              })}
            </div>

            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              {editable && (
                <Card>
                  <h2 className="mb-2 text-sm font-semibold text-slate-200">Add an indicator</h2>
                  <form onSubmit={add} aria-label="Add an indicator" className="space-y-2">
                    <Field label="What would you expect to see?"><input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} required placeholder="e.g. Drone flights over the depot at night" /></Field>
                    <Field label="Details (optional)"><input className={inputClass} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} /></Field>
                    <Field label="Weight">
                      <select className={inputClass} value={weight} onChange={(e) => setWeight(Number(e.target.value))}>
                        {WEIGHTS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
                      </select>
                    </Field>
                    <Button type="submit" variant="secondary" disabled={!title.trim()}>Add indicator</Button>
                  </form>
                  <div className="mt-4 border-t border-charcoal-700 pt-3">
                    {confirmDelete ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm text-slate-300">Delete this problem, its indicators and their history?</span>
                        <Button variant="danger" onClick={removeProblem}>Delete problem</Button>
                        <Button variant="secondary" onClick={() => setConfirmDelete(false)}>Keep it</Button>
                      </div>
                    ) : <button type="button" className="min-h-6 text-xs text-status-critical hover:underline" onClick={() => setConfirmDelete(true)}>Delete this warning problem</button>}
                  </div>
                </Card>
              )}
              <Card>
                <h2 className="mb-2 text-sm font-semibold text-slate-200">Changes</h2>
                {p.events.length === 0 ? <p className="text-sm text-slate-400">No indicator has changed yet.</p> : (
                  <ol aria-label="Indicator changes" className="space-y-2">
                    {p.events.map((e) => (
                      <li key={e.id} className="text-sm">
                        <span className="text-slate-200">{e.indicator_title}</span>{' '}
                        <span className="text-slate-400">{statusLabel(e.from_status)} → </span><span className="font-medium text-slate-100">{statusLabel(e.to_status)}</span>
                        {e.note && <span className="text-slate-300">: {e.note}</span>}
                        <div className="text-xs text-slate-400">{e.user_name ?? 'Someone'} · {fmtTime(e.created_at).slice(0, 16)}</div>
                      </li>
                    ))}
                  </ol>
                )}
              </Card>
            </div>
          </>
        )}
      </LoadState>
    </div>
  )
}
