import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { CaseDecision, MentionableUser } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'

const STATUS = {
  active: { label: 'In force', cls: 'border-status-good/60 text-status-good' },
  superseded: { label: 'Superseded', cls: 'border-charcoal-600 text-slate-400' },
  reversed: { label: 'Reversed', cls: 'border-status-critical/60 text-status-critical' },
} as const

/** An append-only record of what was decided on the case, why, and what else was considered. A decision is
 *  never edited: a newer one supersedes it, or it is reversed with a reason. */
export function DecisionLogCard({ investigationId, editable, people }: { investigationId: string; editable: boolean; people: MentionableUser[] }) {
  const list = useLoad(() => api.continuity.decisions(investigationId), [investigationId])
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [decision, setDecision] = useState('')
  const [rationale, setRationale] = useState('')
  const [alternatives, setAlternatives] = useState('')
  const [supersedes, setSupersedes] = useState('')
  const [reversing, setReversing] = useState<string | null>(null)
  const [reason, setReason] = useState('')

  const items = list.data ?? []
  const byId = new Map(items.map((d) => [d.id, d]))
  const active = items.filter((d) => d.status === 'active')
  const name = (id: string | null) => people.find((p) => p.id === id)?.display_name ?? 'A colleague'

  async function act(fn: () => Promise<unknown>, done: string) {
    setError(null)
    try {
      await fn()
      list.reload()
      setStatus(done)
      return true
    } catch (err) {
      setError(errorText(err, 'The change was not saved.'))
      return false
    }
  }

  async function record(e: FormEvent) {
    e.preventDefault()
    const ok = await act(() => api.continuity.recordDecision(investigationId, {
      title: title.trim(), decision: decision.trim(), rationale: rationale.trim(), alternatives: alternatives.trim(), supersedes_id: supersedes || null,
    }), 'Decision recorded.')
    if (ok) { setTitle(''); setDecision(''); setRationale(''); setAlternatives(''); setSupersedes('') }
  }

  async function reverse(e: FormEvent, d: CaseDecision) {
    e.preventDefault()
    if (await act(() => api.continuity.reverseDecision(investigationId, d.id, reason.trim()), 'Decision reversed.')) { setReversing(null); setReason('') }
  }

  function pickSupersede(id: string) {
    setSupersedes(id)
    const old = byId.get(id)
    if (old && !title) setTitle(old.title)
  }

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Decision log</h2>
        {items.length > 0 && <p className="text-xs text-slate-400">{active.length} in force · {items.length} recorded</p>}
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0 ? (
          <p className="text-sm text-slate-400">No decisions recorded. Record the calls that shape the case, so the next person knows why.</p>
        ) : (
          <ol aria-label="Decisions" className="relative ml-2 space-y-3 border-l border-charcoal-600 pl-4">
            {items.map((d) => (
              <li key={d.id} className="relative">
                <span aria-hidden="true" className={`absolute -left-[1.4rem] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-charcoal-800 ${d.status === 'active' ? 'bg-status-good' : d.status === 'reversed' ? 'bg-status-critical' : 'bg-charcoal-600'}`} />
                <div className="flex flex-wrap items-baseline gap-2">
                  <h3 className={`text-sm font-semibold ${d.status === 'active' ? 'text-slate-100' : 'text-slate-400'}`}>{d.title}</h3>
                  <span className={`rounded border px-1.5 text-[11px] font-medium ${STATUS[d.status].cls}`}>{STATUS[d.status].label}</span>
                  <span className="text-xs text-slate-400">{name(d.decided_by_user_id)} · {fmtTime(d.created_at)}</span>
                </div>
                <p className={`mt-0.5 whitespace-pre-wrap text-sm ${d.status === 'active' ? 'text-slate-200' : 'text-slate-400'}`}>{d.decision}</p>
                <dl className="mt-1 grid gap-x-3 gap-y-0.5 text-xs sm:grid-cols-[auto_1fr]">
                  {d.rationale && <><dt className="text-slate-400">Why</dt><dd className="whitespace-pre-wrap text-slate-300">{d.rationale}</dd></>}
                  {d.alternatives && <><dt className="text-slate-400">Considered</dt><dd className="whitespace-pre-wrap text-slate-300">{d.alternatives}</dd></>}
                  {d.supersedes_id && <><dt className="text-slate-400">Replaces</dt><dd className="text-slate-300">{byId.get(d.supersedes_id)?.decision ?? 'an earlier decision'}</dd></>}
                  {d.superseded_by_id && <><dt className="text-slate-400">Replaced by</dt><dd className="text-slate-300">{byId.get(d.superseded_by_id)?.decision ?? 'a later decision'}</dd></>}
                  {d.status === 'reversed' && <><dt className="text-slate-400">Reversed</dt><dd className="text-slate-300">{d.reversed_reason} ({name(d.reversed_by_user_id)}, {fmtTime(d.reversed_at)})</dd></>}
                </dl>
                {editable && d.status === 'active' && reversing !== d.id && (
                  <div className="mt-1 flex gap-3">
                    <button type="button" aria-label={`Supersede: ${d.title}`} className="min-h-6 text-xs text-accent-400 hover:underline" onClick={() => pickSupersede(d.id)}>
                      Supersede
                    </button>
                    <button type="button" aria-label={`Reverse: ${d.title}`} className="min-h-6 text-xs text-status-critical hover:underline" onClick={() => { setReversing(d.id); setReason('') }}>
                      Reverse
                    </button>
                  </div>
                )}
                {reversing === d.id && (
                  <form onSubmit={(e) => reverse(e, d)} aria-label="Reverse the decision" className="mt-2 space-y-2">
                    <Field label="Why is it reversed?"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} required /></Field>
                    <div className="flex gap-2"><Button type="submit" variant="danger" disabled={!reason.trim()}>Reverse decision</Button><Button variant="secondary" onClick={() => setReversing(null)}>Cancel</Button></div>
                  </form>
                )}
              </li>
            ))}
          </ol>
        )}
      </LoadState>
      {editable && (
        <form onSubmit={record} aria-label="Record a decision" className="mt-4 grid gap-2 border-t border-charcoal-700 pt-3 sm:grid-cols-2">
          <Field label="Decision about"><input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required placeholder="e.g. Scope of the search" /></Field>
          {active.length > 0 ? (
            <Field label="Replaces (optional)">
              <select className={inputClass} value={supersedes} onChange={(e) => pickSupersede(e.target.value)}>
                <option value="">Nothing: a new decision</option>
                {active.map((d) => <option key={d.id} value={d.id}>{d.title}: {d.decision.slice(0, 60)}</option>)}
              </select>
            </Field>
          ) : <div />}
          <div className="sm:col-span-2"><Field label="What was decided"><textarea className={inputClass} rows={2} value={decision} onChange={(e) => setDecision(e.target.value)} maxLength={2000} required /></Field></div>
          <Field label="Why"><textarea className={inputClass} rows={2} value={rationale} onChange={(e) => setRationale(e.target.value)} maxLength={4000} /></Field>
          <Field label="Alternatives considered"><textarea className={inputClass} rows={2} value={alternatives} onChange={(e) => setAlternatives(e.target.value)} maxLength={2000} /></Field>
          <div className="sm:col-span-2"><Button type="submit" variant="secondary" disabled={!title.trim() || !decision.trim()}>Record decision</Button></div>
        </form>
      )}
    </Card>
  )
}
