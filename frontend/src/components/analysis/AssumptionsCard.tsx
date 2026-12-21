import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { AchHypothesis, AssumptionStatus, KeyAssumption } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { ASSUMPTION_STATUSES, assumptionTone } from './achDisplay'

/** Key assumptions check: write down what the analysis takes for granted, say what would prove it
 *  wrong, and test it. The weakest (unsupported, untested) are listed first. */
export function AssumptionsCard({ investigationId, hypotheses, editable }: { investigationId: string; hypotheses: AchHypothesis[]; editable: boolean }) {
  const list = useLoad(() => api.analysis.assumptions(investigationId), [investigationId])
  const [error, setError] = useState<string | null>(null)
  const [statement, setStatement] = useState('')
  const [status, setStatus] = useState<AssumptionStatus>('untested')
  const [basis, setBasis] = useState('')
  const [wrongIf, setWrongIf] = useState('')
  const [hypothesisId, setHypothesisId] = useState('')

  async function act(fn: () => Promise<unknown>) {
    setError(null)
    try {
      await fn()
      list.reload()
      return true
    } catch (err) {
      setError(errorText(err, 'The change was not saved.'))
      return false
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    const ok = await act(() => api.analysis.addAssumption(investigationId, {
      statement: statement.trim(), status, basis: basis.trim(), wrong_if: wrongIf.trim(), hypothesis_id: hypothesisId || null,
    }))
    if (ok) { setStatement(''); setBasis(''); setWrongIf(''); setStatus('untested'); setHypothesisId('') }
  }

  const items = list.data ?? []
  const weak = items.filter((a) => a.status === 'untested' || a.status === 'unsupported').length
  const hypTitle = (id: string | null) => hypotheses.find((h) => h.id === id)?.title

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Key assumptions</h2>
        {items.length > 0 && (
          <p className={`text-xs ${weak ? 'text-status-warning' : 'text-slate-400'}`}>
            {weak ? `${weak} of ${items.length} untested or unsupported` : `All ${items.length} checked`}
          </p>
        )}
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0 ? (
          <p className="text-sm text-slate-400">No assumptions recorded. List what the conclusion depends on but nobody has proved.</p>
        ) : (
          <ul aria-label="Key assumptions" className="space-y-2">
            {items.map((a: KeyAssumption) => (
              <li key={a.id} className="rounded-md border border-charcoal-700 px-3 py-2">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="min-w-0 flex-1 text-sm text-slate-200">{a.statement}</p>
                  {editable ? (
                    <select aria-label={`Status of assumption: ${a.statement}`} value={a.status}
                      className={`rounded border bg-charcoal-900 px-1.5 py-0.5 text-xs font-medium ${assumptionTone(a.status)}`}
                      onChange={(e) => act(() => api.analysis.updateAssumption(investigationId, a.id, { status: e.target.value as AssumptionStatus }))}>
                      {ASSUMPTION_STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                    </select>
                  ) : (
                    <span className={`rounded border px-1.5 py-0.5 text-xs font-medium ${assumptionTone(a.status)}`}>{ASSUMPTION_STATUSES.find((s) => s.value === a.status)?.label}</span>
                  )}
                </div>
                <dl className="mt-1 grid gap-x-4 gap-y-0.5 text-xs sm:grid-cols-[auto_1fr]">
                  {a.basis && <><dt className="text-slate-400">Basis</dt><dd className="text-slate-300">{a.basis}</dd></>}
                  {a.wrong_if && <><dt className="text-slate-400">Wrong if</dt><dd className="text-slate-300">{a.wrong_if}</dd></>}
                  {hypTitle(a.hypothesis_id) && <><dt className="text-slate-400">Underpins</dt><dd className="text-slate-300">{hypTitle(a.hypothesis_id)}</dd></>}
                </dl>
                {editable && (
                  <button type="button" aria-label={`Remove assumption: ${a.statement}`} className="mt-1 min-h-6 text-xs text-status-critical hover:underline"
                    onClick={() => act(() => api.analysis.deleteAssumption(investigationId, a.id))}>Remove</button>
                )}
              </li>
            ))}
          </ul>
        )}
      </LoadState>
      {editable && (
        <form onSubmit={add} aria-label="Add an assumption" className="mt-3 grid gap-2 border-t border-charcoal-700 pt-3 sm:grid-cols-2">
          <div className="sm:col-span-2"><Field label="Assumption"><input className={inputClass} value={statement} onChange={(e) => setStatement(e.target.value)} maxLength={500} required placeholder="e.g. The gate camera clock is correct" /></Field></div>
          <Field label="What it rests on"><input className={inputClass} value={basis} onChange={(e) => setBasis(e.target.value)} maxLength={1000} /></Field>
          <Field label="It would be wrong if…"><input className={inputClass} value={wrongIf} onChange={(e) => setWrongIf(e.target.value)} maxLength={1000} /></Field>
          <Field label="Status">
            <select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value as AssumptionStatus)}>
              {ASSUMPTION_STATUSES.map((s) => <option key={s.value} value={s.value} title={s.hint}>{s.label}</option>)}
            </select>
          </Field>
          {hypotheses.length > 0 && (
            <Field label="Underpins hypothesis (optional)">
              <select className={inputClass} value={hypothesisId} onChange={(e) => setHypothesisId(e.target.value)}>
                <option value="">None</option>
                {hypotheses.map((h) => <option key={h.id} value={h.id}>{h.title}</option>)}
              </select>
            </Field>
          )}
          <div className="sm:col-span-2"><Button type="submit" variant="secondary" disabled={!statement.trim()}>Add assumption</Button></div>
        </form>
      )}
    </Card>
  )
}
