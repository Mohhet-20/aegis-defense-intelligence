import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { useAuth } from '../../context/auth'
import type { AchHypothesis, AnalyticChallenge, KeyAssumption, MentionableUser } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'

const OUTCOME_TEXT = { accepted: 'Accepted: the analysis changes', rebutted: 'Rebutted' } as const

/** Devil's advocacy as a record: anyone who may edit can formally object to the conclusion, a
 *  hypothesis or an assumption; the case owner must answer, and the answer stays on the case. */
export function ChallengesCard({ investigationId, ownerId, hypotheses, editable }: {
  investigationId: string; ownerId: string | null; hypotheses: AchHypothesis[]; editable: boolean
}) {
  const { user } = useAuth()
  const list = useLoad(() => api.analysis.challenges(investigationId), [investigationId])
  const assumptions = useLoad(() => api.analysis.assumptions(investigationId), [investigationId])
  const people = useLoad(() => api.workspace.mentionable(investigationId), [investigationId])
  const [error, setError] = useState<string | null>(null)
  const [target, setTarget] = useState('case:')
  const [body, setBody] = useState('')
  const [answering, setAnswering] = useState<string | null>(null)
  const [answer, setAnswer] = useState('')
  const [outcome, setOutcome] = useState<'accepted' | 'rebutted'>('rebutted')
  const [status, setStatus] = useState<string | null>(null)

  const name = (id: string | null) => (people.data as MentionableUser[] | null)?.find((p) => p.id === id)?.display_name ?? (id === user?.id ? 'You' : 'A colleague')
  const isAdmin = user?.role === 'administrator'
  const canAnswer = (c: AnalyticChallenge) => editable && c.status === 'open' && c.raised_by_user_id !== user?.id && (isAdmin || ownerId === user?.id || ownerId === null)
  const canWithdraw = (c: AnalyticChallenge) => editable && c.status === 'open' && (c.raised_by_user_id === user?.id || isAdmin)

  function targetLabel(c: AnalyticChallenge) {
    if (c.target_type === 'case') return 'The case’s conclusion'
    if (c.target_type === 'hypothesis') return `Hypothesis: ${hypotheses.find((h) => h.id === c.target_id)?.title ?? 'removed'}`
    return `Assumption: ${(assumptions.data as KeyAssumption[] | null)?.find((a) => a.id === c.target_id)?.statement ?? 'removed'}`
  }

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

  async function raise(e: FormEvent) {
    e.preventDefault()
    const [type, id] = target.split(':')
    if (await act(() => api.analysis.raiseChallenge(investigationId, { target_type: type, target_id: id || null, body: body.trim() }), 'Challenge raised; the case owner has been notified.')) setBody('')
  }

  async function respond(e: FormEvent, c: AnalyticChallenge) {
    e.preventDefault()
    if (await act(() => api.analysis.respondChallenge(investigationId, c.id, { response: answer.trim(), outcome }), 'Answer recorded.')) {
      setAnswering(null); setAnswer('')
    }
  }

  const items = [...(list.data ?? [])].sort((a, b) => Number(b.status === 'open') - Number(a.status === 'open'))
  const open = items.filter((c) => c.status === 'open').length

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Challenges</h2>
        {items.length > 0 && <p className={`text-xs ${open ? 'text-status-warning' : 'text-slate-400'}`}>{open ? `${open} awaiting an answer` : 'All answered'}</p>}
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0 ? (
          <p className="text-sm text-slate-400">No challenges. A challenge is a formal “are we sure?”: the owner answers it on the record.</p>
        ) : (
          <ul aria-label="Challenges" className="space-y-2">
            {items.map((c) => (
              <li key={c.id} className={`rounded-md border px-3 py-2 ${c.status === 'open' ? 'border-status-warning/50' : 'border-charcoal-700'}`}>
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
                  <span className="font-medium text-slate-300">{targetLabel(c)}</span>
                  <span className={c.status === 'open' ? 'text-status-warning' : 'text-slate-400'}>
                    {c.status === 'open' ? 'Open' : c.status === 'withdrawn' ? 'Withdrawn' : OUTCOME_TEXT[c.outcome ?? 'rebutted']}
                  </span>
                </div>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-200">{c.body}</p>
                <p className="mt-0.5 text-xs text-slate-400">Raised by {name(c.raised_by_user_id)} · {fmtTime(c.created_at)}</p>
                {c.status === 'answered' && (
                  <div className="mt-2 border-l-2 border-accent-500 pl-2">
                    <p className="whitespace-pre-wrap text-sm text-slate-200">{c.response}</p>
                    <p className="text-xs text-slate-400">Answered by {name(c.responded_by_user_id)} · {fmtTime(c.responded_at)}</p>
                  </div>
                )}
                {(canAnswer(c) || canWithdraw(c)) && answering !== c.id && (
                  <div className="mt-1 flex gap-3">
                    {canAnswer(c) && <button type="button" className="min-h-6 text-xs text-accent-400 hover:underline" onClick={() => { setAnswering(c.id); setAnswer('') }}>Answer</button>}
                    {canWithdraw(c) && <button type="button" className="min-h-6 text-xs text-slate-400 hover:underline" onClick={() => act(() => api.analysis.withdrawChallenge(investigationId, c.id), 'Challenge withdrawn.')}>Withdraw</button>}
                  </div>
                )}
                {answering === c.id && (
                  <form onSubmit={(e) => respond(e, c)} aria-label="Answer the challenge" className="mt-2 space-y-2">
                    <Field label="Answer"><textarea className={inputClass} rows={3} value={answer} onChange={(e) => setAnswer(e.target.value)} maxLength={2000} required /></Field>
                    <fieldset className="flex flex-wrap gap-4 text-sm text-slate-300">
                      <legend className="mb-1 text-xs font-medium text-slate-400">Outcome</legend>
                      <label className="flex items-center gap-1.5"><input type="radio" name={`outcome-${c.id}`} checked={outcome === 'rebutted'} onChange={() => setOutcome('rebutted')} /> Rebutted: the analysis stands</label>
                      <label className="flex items-center gap-1.5"><input type="radio" name={`outcome-${c.id}`} checked={outcome === 'accepted'} onChange={() => setOutcome('accepted')} /> Accepted: the analysis changes</label>
                    </fieldset>
                    <div className="flex gap-2">
                      <Button type="submit" disabled={!answer.trim()}>Record answer</Button>
                      <Button variant="secondary" onClick={() => setAnswering(null)}>Cancel</Button>
                    </div>
                  </form>
                )}
              </li>
            ))}
          </ul>
        )}
      </LoadState>
      {editable && (
        <form onSubmit={raise} aria-label="Raise a challenge" className="mt-3 space-y-2 border-t border-charcoal-700 pt-3">
          <Field label="Challenge">
            <select className={inputClass} value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="case:">The case’s conclusion</option>
              {hypotheses.length > 0 && <optgroup label="Hypotheses">{hypotheses.map((h) => <option key={h.id} value={`hypothesis:${h.id}`}>{h.title}</option>)}</optgroup>}
              {(assumptions.data ?? []).length > 0 && <optgroup label="Assumptions">{(assumptions.data ?? []).map((a) => <option key={a.id} value={`assumption:${a.id}`}>{a.statement.slice(0, 80)}</option>)}</optgroup>}
            </select>
          </Field>
          <Field label="Why it may be wrong"><textarea className={inputClass} rows={3} value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} required placeholder="Argue the other side: what else explains the evidence?" /></Field>
          <Button type="submit" variant="secondary" disabled={!body.trim()}>Raise challenge</Button>
        </form>
      )}
    </Card>
  )
}
