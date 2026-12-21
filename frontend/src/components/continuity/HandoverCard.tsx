import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { useAuth } from '../../context/auth'
import type { CaseHandover, MentionableUser } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'

function Brief({ h }: { h: CaseHandover }) {
  const s = h.snapshot ?? {}
  const facts = [
    s.health_score != null ? `Health ${s.health_score}/100` : null,
    s.open_tasks != null ? `${s.open_tasks} open task${s.open_tasks === 1 ? '' : 's'}` : null,
    s.open_challenges ? `${s.open_challenges} open challenge${s.open_challenges === 1 ? '' : 's'}` : null,
    s.weak_assumptions ? `${s.weak_assumptions} unchecked assumption${s.weak_assumptions === 1 ? '' : 's'}` : null,
    s.leading_hypothesis ? `Leading hypothesis: ${s.leading_hypothesis}` : null,
    s.due_date ? `Due ${s.due_date}` : null,
  ].filter(Boolean) as string[]
  return (
    <div className="space-y-1.5">
      <p className="whitespace-pre-wrap text-sm text-slate-200">{h.summary}</p>
      <dl className="grid gap-x-3 gap-y-0.5 text-xs sm:grid-cols-[auto_1fr]">
        {h.next_steps && <><dt className="text-slate-400">Next steps</dt><dd className="whitespace-pre-wrap text-slate-300">{h.next_steps}</dd></>}
        {h.open_questions && <><dt className="text-slate-400">Open questions</dt><dd className="whitespace-pre-wrap text-slate-300">{h.open_questions}</dd></>}
        {h.risks && <><dt className="text-slate-400">Risks</dt><dd className="whitespace-pre-wrap text-slate-300">{h.risks}</dd></>}
      </dl>
      {facts.length > 0 && (
        <ul aria-label="Case state at handover" className="flex flex-wrap gap-1.5">
          {facts.map((f) => <li key={f} className="rounded border border-charcoal-600 px-1.5 py-0.5 text-[11px] text-slate-300">{f}</li>)}
        </ul>
      )}
    </div>
  )
}

/** Handing the case to someone else: a written brief plus a snapshot of the case, which the recipient
 *  acknowledges. Optionally makes them the owner. */
export function HandoverCard({ investigationId, editable, people, onChanged }: {
  investigationId: string; editable: boolean; people: MentionableUser[]; onChanged: () => void
}) {
  const { user } = useAuth()
  const list = useLoad(() => api.continuity.handovers(investigationId), [investigationId])
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [open, setOpen] = useState(false)
  const [to, setTo] = useState('')
  const [summary, setSummary] = useState('')
  const [nextSteps, setNextSteps] = useState('')
  const [questions, setQuestions] = useState('')
  const [risks, setRisks] = useState('')
  const [reassign, setReassign] = useState(true)
  const [ackNote, setAckNote] = useState('')

  const items = list.data ?? []
  const pending = items.find((h) => h.status === 'pending')
  const name = (id: string | null) => (id === user?.id ? 'you' : people.find((p) => p.id === id)?.display_name ?? 'a colleague')
  const others = people.filter((p) => p.id !== user?.id)

  async function act(fn: () => Promise<unknown>, done: string) {
    setError(null)
    try {
      await fn()
      list.reload()
      onChanged()
      setStatus(done)
      return true
    } catch (err) {
      setError(errorText(err, 'The change was not saved.'))
      return false
    }
  }

  async function send(e: FormEvent) {
    e.preventDefault()
    const ok = await act(() => api.continuity.createHandover(investigationId, {
      to_user_id: to, summary: summary.trim(), next_steps: nextSteps.trim(), open_questions: questions.trim(), risks: risks.trim(), reassign,
    }), 'Handover sent; they have been notified.')
    if (ok) { setOpen(false); setSummary(''); setNextSteps(''); setQuestions(''); setRisks(''); setTo('') }
  }

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Handover</h2>
        {editable && !pending && !open && <Button variant="secondary" onClick={() => setOpen(true)}>Hand over this case</Button>}
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <p role="status" className="sr-only">{status}</p>

      {pending && (
        <section aria-label="Handover waiting for acknowledgement" className="mb-3 rounded-md border border-status-warning/60 bg-status-warning/5 p-3">
          <p className="mb-2 text-xs font-medium text-status-warning">
            Waiting for {name(pending.to_user_id)} to acknowledge · from {name(pending.from_user_id)} · {fmtTime(pending.created_at)}
            {pending.reassigned ? ' · ownership passed' : ''}
          </p>
          <Brief h={pending} />
          {pending.to_user_id === user?.id && editable && (
            <form onSubmit={(e) => { e.preventDefault(); void act(() => api.continuity.acknowledgeHandover(investigationId, pending.id, ackNote.trim()), 'Handover acknowledged.').then(() => setAckNote('')) }}
              aria-label="Acknowledge the handover" className="mt-3 flex flex-wrap items-end gap-2">
              <div className="min-w-[12rem] flex-1"><Field label="Note for the sender (optional)"><input className={inputClass} value={ackNote} onChange={(e) => setAckNote(e.target.value)} maxLength={1000} /></Field></div>
              <Button type="submit">Acknowledge handover</Button>
            </form>
          )}
          {editable && (pending.from_user_id === user?.id || user?.role === 'administrator') && (
            <button type="button" className="mt-2 min-h-6 text-xs text-slate-400 hover:underline" onClick={() => act(() => api.continuity.cancelHandover(investigationId, pending.id), 'Handover cancelled.')}>
              Cancel handover
            </button>
          )}
        </section>
      )}

      {open && (
        <form onSubmit={send} aria-label="Write a handover brief" className="mb-3 grid gap-2 sm:grid-cols-2">
          <Field label="Hand over to">
            <select className={inputClass} value={to} onChange={(e) => setTo(e.target.value)} required>
              <option value="">Choose a person</option>
              {others.map((p) => <option key={p.id} value={p.id}>{p.display_name}</option>)}
            </select>
          </Field>
          <label className="flex items-center gap-2 self-end pb-2 text-sm text-slate-300">
            <input type="checkbox" checked={reassign} onChange={(e) => setReassign(e.target.checked)} /> Make them the owner
          </label>
          <div className="sm:col-span-2"><Field label="Where the case stands"><textarea className={inputClass} rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={4000} required /></Field></div>
          <Field label="Next steps"><textarea className={inputClass} rows={2} value={nextSteps} onChange={(e) => setNextSteps(e.target.value)} maxLength={2000} /></Field>
          <Field label="Open questions"><textarea className={inputClass} rows={2} value={questions} onChange={(e) => setQuestions(e.target.value)} maxLength={2000} /></Field>
          <div className="sm:col-span-2"><Field label="Risks and deadlines"><textarea className={inputClass} rows={2} value={risks} onChange={(e) => setRisks(e.target.value)} maxLength={2000} /></Field></div>
          <p className="text-xs text-slate-400 sm:col-span-2">The brief keeps a snapshot of the case as it is now: health, open tasks and challenges, unchecked assumptions and the leading hypothesis.</p>
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={!to || !summary.trim()}>Send handover</Button>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
          </div>
        </form>
      )}

      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.filter((h) => h.status !== 'pending').length === 0 ? (
          !pending && !open && <p className="text-sm text-slate-400">No handovers yet. When the case changes hands, write a brief so nothing is lost.</p>
        ) : (
          <details className="text-sm">
            <summary className="cursor-pointer py-1 text-slate-300">Earlier handovers ({items.filter((h) => h.status !== 'pending').length})</summary>
            <ul aria-label="Earlier handovers" className="mt-2 space-y-3">
              {items.filter((h) => h.status !== 'pending').map((h) => (
                <li key={h.id} className="rounded-md border border-charcoal-700 p-3">
                  <p className="mb-1 text-xs text-slate-400">
                    From {name(h.from_user_id)} to {name(h.to_user_id)} · {fmtTime(h.created_at)} ·{' '}
                    {h.status === 'acknowledged' ? `acknowledged ${fmtTime(h.acknowledged_at)}` : 'cancelled'}
                  </p>
                  <Brief h={h} />
                  {h.ack_note && <p className="mt-1 border-l-2 border-accent-500 pl-2 text-xs text-slate-300">{h.ack_note}</p>}
                </li>
              ))}
            </ul>
          </details>
        )}
      </LoadState>
    </Card>
  )
}
