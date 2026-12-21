import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { CasePolicy } from '../../types/workspace'
import { Button, Card, ErrorState, Spinner, inputClass } from '../ui/Primitives'

const PRIORITIES = ['urgent', 'high', 'normal', 'low'] as const
type Days = Record<(typeof PRIORITIES)[number], string>

const toDays = (p: CasePolicy): Days =>
  Object.fromEntries(PRIORITIES.map((k) => [k, p.due_days[k] === null ? '' : String(p.due_days[k])])) as Days

/** Default due dates by priority and the close rule. Enforced by the server; this panel only edits them. */
export function CasePolicyPanel() {
  const [policy, setPolicy] = useState<CasePolicy | null>(null)
  const [days, setDays] = useState<Days | null>(null)
  const [closeRule, setCloseRule] = useState(false)
  const [challengeRule, setChallengeRule] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.workspace.casePolicy().then(
      (p) => { setPolicy(p); setDays(toDays(p)); setCloseRule(p.close_requires_tasks_done); setChallengeRule(p.close_requires_challenges_answered) },
      (e) => setError((e as Error).message),
    )
  }, [])

  if (!policy || !days) return error ? <ErrorState message={error} /> : <Spinner />

  const invalid = PRIORITIES.filter((k) => days[k] !== '' && !(/^\d+$/.test(days[k]) && Number(days[k]) <= 365))
  const dirty = closeRule !== policy.close_requires_tasks_done || challengeRule !== policy.close_requires_challenges_answered || PRIORITIES.some((k) => days[k] !== toDays(policy)[k])

  async function save() {
    if (!days) return
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      const next = await api.workspace.updateCasePolicy({
        due_days: Object.fromEntries(PRIORITIES.map((k) => [k, days[k] === '' ? null : Number(days[k])])) as CasePolicy['due_days'],
        close_requires_tasks_done: closeRule,
        close_requires_challenges_answered: challengeRule,
      })
      setPolicy(next)
      setDays(toDays(next))
      setSaved('Saved. New investigations use these defaults; existing due dates are unchanged.')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="max-w-3xl">
      <h2 className="mb-1 text-sm font-semibold text-slate-200">Case policy</h2>
      <p className="mb-4 text-sm text-slate-400">
        A default due date fills in when someone creates an investigation without one, counted in days from creation. Leave a priority
        empty for no default. Changes apply to investigations created afterwards and are recorded in the audit log.
      </p>
      <fieldset>
        <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Default due date (days)</legend>
        <div className="grid gap-3 sm:grid-cols-4">
          {PRIORITIES.map((k) => (
            <label key={k} className="text-sm text-slate-300">
              <span className="mb-1 block capitalize">{k}</span>
              <input
                className={inputClass}
                inputMode="numeric"
                value={days[k]}
                placeholder="none"
                aria-invalid={invalid.includes(k) || undefined}
                onChange={(e) => { setSaved(null); setDays({ ...days, [k]: e.target.value.trim() }) }}
              />
            </label>
          ))}
        </div>
        {invalid.length > 0 && <p className="mt-2 text-xs text-status-critical">Use a whole number of days from 0 to 365, or leave it empty.</p>}
      </fieldset>
      <label className="mt-5 flex items-start gap-3 text-sm text-slate-200">
        <input type="checkbox" className="mt-0.5 h-4 w-4" checked={closeRule} onChange={(e) => { setSaved(null); setCloseRule(e.target.checked) }} />
        <span>
          Require every task to be done before a case is closed
          <span className="block text-xs text-slate-400">Closing a case with open tasks is refused and says how many are open. Deleting a task also clears it.</span>
        </span>
      </label>
      <label className="mt-3 flex items-start gap-3 text-sm text-slate-200">
        <input type="checkbox" className="mt-0.5 h-4 w-4" checked={challengeRule} onChange={(e) => { setSaved(null); setChallengeRule(e.target.checked) }} />
        <span>
          Require every analytic challenge to be answered before a case is closed
          <span className="block text-xs text-slate-400">A devil’s-advocate challenge on the Analysis tab must be accepted, rebutted or withdrawn first.</span>
        </span>
      </label>
      {error && <div className="mt-3"><ErrorState message={error} /></div>}
      {saved && <p role="status" className="mt-3 text-sm text-status-good">{saved}</p>}
      <div className="mt-4">
        <Button onClick={save} disabled={busy || !dirty || invalid.length > 0}>{busy ? 'Saving…' : 'Save'}</Button>
      </div>
    </Card>
  )
}
