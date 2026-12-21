import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { DeceptionAnswerValue, DeceptionOverview } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { ANSWERS, LEVELS, riskLevel } from './productDisplay'

const SHORT: Record<string, string> = { mom: 'MOM', pop: 'POP', moses: 'MOSES', eve: 'EVE' }

/** Bar per question group: the share of the group's points, toned by the same thresholds as the overall risk. */
function GroupBar({ name, title, pct }: { name: string; title: string; pct: number }) {
  const lv = LEVELS[riskLevel(pct)]
  return (
    <div className="grid grid-cols-[4.5rem_1fr_3rem] items-center gap-2 text-xs" title={`${title}: ${pct}%`}>
      <span className="font-mono font-semibold text-slate-200">{name}</span>
      <span className="h-2 overflow-hidden rounded-full bg-charcoal-700" aria-hidden="true">
        <span className={`block h-full rounded-full ${lv.bar}`} style={{ width: `${Math.max(pct, 2)}%` }} />
      </span>
      <span className="text-right font-mono text-slate-200"><span className="sr-only">{title}: </span>{pct}%</span>
    </div>
  )
}

/** The deception check: twelve questions in the four classic groups (motive/opportunity/means, past opposition
 *  practices, manipulability of sources, evaluation of evidence), with hints the platform finds in the case. */
export function DeceptionCheckCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const loaded = useLoad(() => api.products.deception(investigationId), [investigationId])
  const [latest, setLatest] = useState<DeceptionOverview | null>(null)
  const data = latest ?? (loaded.data && Array.isArray(loaded.data.groups) ? loaded.data : null)
  const [open, setOpen] = useState(false)
  const [answers, setAnswers] = useState<Record<string, { answer: DeceptionAnswerValue | ''; note: string }>>({})
  const [summary, setSummary] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const last = data?.checks[0]
  const keys = data ? data.groups.flatMap((g) => g.questions.map((q) => q.key)) : []
  const complete = keys.length > 0 && keys.every((k) => answers[k]?.answer)
  const set = (k: string, patch: Partial<{ answer: DeceptionAnswerValue | ''; note: string }>) =>
    setAnswers((a) => ({ ...a, [k]: { ...(a[k] ?? { answer: '', note: '' }), ...patch } }))

  function start() {
    // Start from the last check so re-assessing is a review, not a blank sheet.
    setAnswers(last ? Object.fromEntries(Object.entries(last.answers).map(([k, v]) => [k, { ...v }])) : {})
    setOpen(true)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const body = Object.fromEntries(Object.entries(answers).map(([k, v]) => [k, { answer: v.answer, note: v.note.trim() }]))
      const r = await api.products.addDeception(investigationId, { answers: body, summary: summary.trim() })
      setLatest(r); setOpen(false); setSummary('')
      setStatus(`Deception check recorded: ${r.checks[0]?.risk ?? 0}% risk.`)
    } catch (err) { setError(errorText(err, 'The check was not saved.')) }
  }

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Deception check</h2>
        {last && <p className={`text-xs font-semibold ${LEVELS[last.level].tone}`}>{LEVELS[last.level].label} <span className="font-mono text-base">{last.risk}%</span></p>}
      </div>
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={loaded.loading && !data} error={loaded.error}>
        {data && (
          <>
            {last ? (
              <div className="space-y-1.5" aria-label="Risk by question group" role="group">
                {data.groups.map((g) => <GroupBar key={g.key} name={SHORT[g.key] ?? g.key} title={g.title} pct={last.groups[g.key] ?? 0} />)}
                <p className="pt-1 text-xs text-slate-400">By {last.assessed_by_name}, {fmtTime(last.created_at).slice(0, 16)}{last.summary ? `: ${last.summary}` : ''}. “Unknown” counts as half a yes: not knowing is not reassurance.</p>
              </div>
            ) : <p className="text-sm text-slate-300">Could this reporting be planted? No deception check yet on this case.</p>}
            {Object.keys(data.hints).length > 0 && (
              <ul aria-label="What the case suggests" className="mt-3 space-y-1 rounded border border-status-warning/40 bg-status-warning/5 p-2 text-xs text-slate-200">
                {Object.entries(data.hints).map(([k, t]) => <li key={k}><span className="font-semibold text-status-warning">From the case: </span>{t}</li>)}
              </ul>
            )}
            {editable && !open && <div className="mt-3"><Button variant="secondary" onClick={start}>{last ? 'Re-assess' : 'Run the check'}</Button></div>}
            {open && (
              <form onSubmit={submit} aria-label="Deception check" className="mt-3 space-y-3 border-t border-charcoal-700 pt-3">
                {data.groups.map((g) => (
                  <fieldset key={g.key} className="space-y-2">
                    <legend className="text-xs font-semibold uppercase tracking-wide text-slate-400">{SHORT[g.key]}: {g.title}</legend>
                    {g.questions.map((q) => (
                      <div key={q.key} className="rounded border border-charcoal-700 p-2">
                        <p className="text-sm text-slate-100" id={`dq-${q.key}`}>{q.text}</p>
                        {data.hints[q.key] && <p className="text-xs text-status-warning">{data.hints[q.key]}</p>}
                        <div className="mt-1 grid gap-2 sm:grid-cols-[auto_1fr] sm:items-center">
                          <div role="radiogroup" aria-labelledby={`dq-${q.key}`} className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-200">
                            {ANSWERS.map((a) => (
                              <label key={a.key} className="flex min-h-6 items-center gap-1">
                                <input type="radio" name={`dq-${q.key}`} checked={answers[q.key]?.answer === a.key} onChange={() => set(q.key, { answer: a.key })} />{a.label}
                              </label>
                            ))}
                          </div>
                          <input aria-label={`Note on: ${q.text}`} className={inputClass} placeholder="Note (optional)" maxLength={1000}
                            value={answers[q.key]?.note ?? ''} onChange={(e) => set(q.key, { note: e.target.value })} />
                        </div>
                      </div>
                    ))}
                  </fieldset>
                ))}
                <Field label="Summary (optional)"><textarea className={inputClass} rows={2} value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={2000} /></Field>
                <div className="flex gap-2"><Button type="submit" disabled={!complete}>Record check</Button><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button></div>
                {!complete && <p className="text-xs text-slate-400">Answer all twelve questions to record the check.</p>}
                {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
              </form>
            )}
          </>
        )}
      </LoadState>
    </Card>
  )
}
