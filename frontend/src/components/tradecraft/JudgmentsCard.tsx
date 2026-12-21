import { BayesLedgerPanel } from '../chains/BayesLedgerPanel'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { JudgmentConfidence, KeyJudgment } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { CONFIDENCES, termFor } from './tradecraftDisplay'

/** Where on 0–100% the estimate sits; the number is always written beside it. */
function ProbabilityBar({ p, history }: { p: number; history: number[] }) {
  return (
    <div className="relative h-2 w-full rounded-full bg-charcoal-700" aria-hidden="true">
      <span className="absolute inset-y-0 left-1/2 w-px bg-charcoal-500" />
      {history.slice(0, -1).map((h, i) => (
        <span key={i} className="absolute top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full border border-slate-400 bg-charcoal-800" style={{ left: `${h}%` }} />
      ))}
      <span className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent-500 ring-2 ring-charcoal-800" style={{ left: `${p}%` }} />
    </div>
  )
}

function JudgmentItem({ j, investigationId, editable, onChanged }: { j: KeyJudgment; investigationId: string; editable: boolean; onChanged: (msg: string) => void }) {
  const [mode, setMode] = useState<'none' | 'revise' | 'resolve' | 'withdraw'>('none')
  const [weighing, setWeighing] = useState(false)
  const [p, setP] = useState(j.probability)
  const [conf, setConf] = useState<JudgmentConfidence>(j.confidence)
  const [reason, setReason] = useState('')
  const [outcome, setOutcome] = useState<'yes' | 'no' | ''>('')
  const [error, setError] = useState<string | null>(null)
  const short = j.statement.length > 60 ? `${j.statement.slice(0, 57)}…` : j.statement

  async function run(e: FormEvent, fn: () => Promise<unknown>, msg: string) {
    e.preventDefault()
    setError(null)
    try { await fn(); setMode('none'); setReason(''); onChanged(msg) } catch (err) { setError(errorText(err, 'The change was not saved.')) }
  }

  return (
    <li className={`rounded-md border p-3 ${j.overdue ? 'border-status-warning/60' : 'border-charcoal-700'} bg-charcoal-900/40`}>
      <p className={`text-sm ${j.status === 'withdrawn' ? 'text-slate-500 line-through' : 'text-slate-100'}`}>{j.statement}</p>
      <div className="mt-2 grid grid-cols-[1fr_auto] items-center gap-3">
        <ProbabilityBar p={j.probability} history={j.revisions.map((r) => r.probability)} />
        <span className="text-xs text-slate-200"><span className="font-mono font-semibold">{j.probability}%</span> {j.term}</span>
      </div>
      <p className="mt-1 text-xs text-slate-400">
        {j.confidence[0].toUpperCase() + j.confidence.slice(1)} confidence{j.author_name ? ` · ${j.author_name}` : ''}
        {j.revisions.length > 1 && ` · revised ${j.revisions.map((r) => `${r.probability}%`).join(' → ')}`}
        {j.resolve_by && j.status === 'open' && <span className={j.overdue ? 'font-semibold text-status-warning' : ''}>{` · ${j.overdue ? 'outcome due since' : 'known by'} ${j.resolve_by}`}</span>}
      </p>
      {j.status === 'resolved' && (
        <p className="mt-1 text-xs">
          <span className={`font-semibold ${j.outcome ? 'text-status-good' : 'text-status-serious'}`}>{j.outcome ? 'It happened' : 'It did not happen'}</span>
          <span className="text-slate-400"> · Brier {j.brier?.toFixed(3)}{j.outcome_note ? ` · ${j.outcome_note}` : ''}</span>
        </p>
      )}
      {j.status === 'withdrawn' && <p className="mt-1 text-xs text-slate-400">Withdrawn: {j.outcome_note}</p>}
      {error && <p role="alert" className="mt-1 text-xs text-status-critical">{error}</p>}
      {editable && j.status === 'open' && mode === 'none' && (
        <div className="mt-1 flex flex-wrap gap-3">
          {(['revise', 'resolve', 'withdraw'] as const).map((m) => (
            <button key={m} type="button" aria-label={`${m[0].toUpperCase() + m.slice(1)}: ${short}`}
              className={`min-h-6 text-xs hover:underline ${m === 'withdraw' ? 'text-slate-400' : 'text-accent-400'}`} onClick={() => setMode(m)}>
              {m[0].toUpperCase() + m.slice(1)}
            </button>
          ))}
        </div>
      )}
      {j.status !== 'withdrawn' && mode === 'none' && (
        <button type="button" aria-expanded={weighing} aria-label={`${weighing ? 'Hide evidence ledger' : 'Evidence ledger'}: ${short}`} className="mt-1 min-h-6 text-xs text-accent-400 hover:underline" onClick={() => setWeighing(!weighing)}>
          {weighing ? 'Hide evidence ledger' : 'Evidence ledger'}
        </button>
      )}
      {weighing && mode === 'none' && <BayesLedgerPanel investigationId={investigationId} judgmentId={j.id} editable={editable} />}
      {mode === 'revise' && (
        <form aria-label={`Revise: ${short}`} className="mt-2 space-y-2" onSubmit={(e) => run(e, () => api.tradecraft.reviseJudgment(investigationId, j.id, { probability: p, confidence: conf, reason: reason.trim() }), 'Estimate revised.')}>
          <Field label={`Probability: ${p}% (${termFor(p)})`}><input type="range" min={1} max={99} value={p} onChange={(e) => setP(Number(e.target.value))} className="w-full accent-accent-500" /></Field>
          <Field label="Confidence"><select className={inputClass} value={conf} onChange={(e) => setConf(e.target.value as JudgmentConfidence)}>{CONFIDENCES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
          <Field label="Why it changed"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Field>
          <div className="flex gap-2"><Button type="submit" disabled={p === j.probability && conf === j.confidence}>Save estimate</Button><Button variant="secondary" onClick={() => setMode('none')}>Cancel</Button></div>
        </form>
      )}
      {mode === 'resolve' && (
        <form aria-label={`Resolve: ${short}`} className="mt-2 space-y-2" onSubmit={(e) => run(e, () => api.tradecraft.resolveJudgment(investigationId, j.id, { outcome: outcome === 'yes', note: reason.trim() }), 'Outcome recorded.')}>
          <fieldset className="flex flex-wrap gap-4 text-sm text-slate-200">
            <legend className="mb-1 text-xs font-medium text-slate-400">What happened?</legend>
            <label className="flex min-h-6 items-center gap-2"><input type="radio" name={`o-${j.id}`} checked={outcome === 'yes'} onChange={() => setOutcome('yes')} />It happened / it was true</label>
            <label className="flex min-h-6 items-center gap-2"><input type="radio" name={`o-${j.id}`} checked={outcome === 'no'} onChange={() => setOutcome('no')} />It did not</label>
          </fieldset>
          <Field label="How we know (optional)"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} /></Field>
          <div className="flex gap-2"><Button type="submit" disabled={!outcome}>Record outcome</Button><Button variant="secondary" onClick={() => setMode('none')}>Cancel</Button></div>
        </form>
      )}
      {mode === 'withdraw' && (
        <form aria-label={`Withdraw: ${short}`} className="mt-2 space-y-2" onSubmit={(e) => run(e, () => api.tradecraft.withdrawJudgment(investigationId, j.id, reason.trim()), 'Judgment withdrawn.')}>
          <Field label="Reason"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} required /></Field>
          <div className="flex gap-2"><Button type="submit" variant="danger" disabled={!reason.trim()}>Withdraw</Button><Button variant="secondary" onClick={() => setMode('none')}>Cancel</Button></div>
        </form>
      )}
    </li>
  )
}

/** Key judgments: estimates with a probability, revised as evidence arrives and scored once the outcome is known. */
export function JudgmentsCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const list = useLoad(() => api.tradecraft.judgments(investigationId), [investigationId])
  const [statement, setStatement] = useState('')
  const [p, setP] = useState(60)
  const [conf, setConf] = useState<JudgmentConfidence>('moderate')
  const [resolveBy, setResolveBy] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const items = Array.isArray(list.data) ? list.data : []
  const open = items.filter((j) => j.status === 'open')
  const settled = items.filter((j) => j.status !== 'open')

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await api.tradecraft.createJudgment(investigationId, { statement: statement.trim(), probability: p, confidence: conf, resolve_by: resolveBy || null })
      setStatement(''); setResolveBy(''); setP(60); setConf('moderate')
      setStatus('Judgment recorded.')
      list.reload()
    } catch (err) { setError(errorText(err, 'The judgment was not saved.')) }
  }

  const changed = (msg: string) => { setStatus(msg); list.reload() }

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Key judgments</h2>
        <Link to="/calibration" className="text-xs text-accent-400 hover:underline">How well calibrated are we?</Link>
      </div>
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0 ? <p className="text-sm text-slate-400">No judgments yet. State what you think is true or will happen, and how likely; you will be scored when the outcome is known.</p> : (
          <>
            {open.length > 0 && <ul aria-label="Open judgments" className="space-y-2">{open.map((j) => <JudgmentItem key={`${j.id}:${j.probability}:${j.status}`} j={j} investigationId={investigationId} editable={editable} onChanged={changed} />)}</ul>}
            {settled.length > 0 && (
              <>
                <h3 className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-slate-400">Settled</h3>
                <ul aria-label="Settled judgments" className="space-y-2">{settled.map((j) => <JudgmentItem key={j.id} j={j} investigationId={investigationId} editable={false} onChanged={changed} />)}</ul>
              </>
            )}
          </>
        )}
      </LoadState>
      {editable && (
        <form onSubmit={add} aria-label="New judgment" className="mt-4 space-y-2 border-t border-charcoal-700 pt-3">
          <Field label="We judge that…"><textarea className={inputClass} rows={2} value={statement} onChange={(e) => setStatement(e.target.value)} maxLength={1000} placeholder="e.g. the same crew will return to the depot within a month" /></Field>
          <Field label={`Probability: ${p}% (${termFor(p)})`}><input type="range" min={1} max={99} value={p} onChange={(e) => setP(Number(e.target.value))} className="w-full accent-accent-500" /></Field>
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Confidence"><select className={inputClass} value={conf} onChange={(e) => setConf(e.target.value as JudgmentConfidence)}>{CONFIDENCES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
            <Field label="Known by (optional)"><input type="date" className={inputClass} value={resolveBy} onChange={(e) => setResolveBy(e.target.value)} /></Field>
          </div>
          <Button type="submit" disabled={!statement.trim()}>Record judgment</Button>
          {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
        </form>
      )}
    </Card>
  )
}
