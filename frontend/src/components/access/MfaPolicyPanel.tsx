import { useEffect, useId, useState, type FormEvent } from 'react'
import { governanceApi } from '../../api/governance'
import type { Role, SecurityPolicy } from '../../types/api'
import { Button, Card, ErrorState, Spinner } from '../ui/Primitives'

const ROLE_HELP: Record<Role, string> = {
  administrator: 'Manages accounts, roles and organization settings.',
  analyst: 'Reviews events, runs analytics and models.',
  investigator: 'Works investigations and evidence.',
  viewer: 'Read-only access.',
}

/** Which roles must use two-factor sign-in. Enforced by the server; this panel only edits it. */
export function MfaPolicyPanel({ myRole }: { myRole: Role | undefined }) {
  const ids = useId()
  const [policy, setPolicy] = useState<SecurityPolicy | null>(null)
  const [selected, setSelected] = useState<Set<Role>>(new Set())
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    governanceApi.securityPolicy().then(
      (p) => {
        setPolicy(p)
        setSelected(new Set(p.mfa_required_roles))
      },
      (e) => setError((e as Error).message),
    )
  }, [])

  if (!policy) return error ? <ErrorState message={error} /> : <Spinner />

  const current = new Set(policy.mfa_required_roles)
  const dirty = selected.size !== current.size || [...selected].some((r) => !current.has(r))
  const newlyRequired = policy.coverage.filter((c) => selected.has(c.role) && !current.has(c.role))
  const willBeAsked = newlyRequired.reduce((n, c) => n + (c.active_users - c.enrolled), 0)

  const toggle = (role: Role) => {
    setSaved(null)
    setSelected((s) => {
      const next = new Set(s)
      if (next.has(role)) next.delete(role)
      else next.add(role)
      return next
    })
  }

  const save = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      const p = await governanceApi.updateSecurityPolicy([...selected])
      setPolicy(p)
      setSelected(new Set(p.mfa_required_roles))
      setSaved(p.mfa_required_roles.length ? 'Policy saved.' : 'Policy saved: two-factor sign-in is optional for everyone.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <form onSubmit={save} className="space-y-4">
        <fieldset aria-describedby={`${ids}-help`}>
          <legend className="text-sm font-semibold text-slate-100">Require two-factor sign-in for these roles</legend>
          <p id={`${ids}-help`} className="mt-1 text-xs leading-relaxed text-slate-400">
            Members of a ticked role who have not set up two-factor sign-in are shown the setup screen at their next sign-in, or within one
            access-token lifetime if they are signed in now, and can reach nothing else until it is on. Shared public-demo accounts are exempt.
          </p>
          <ul className="mt-3 divide-y divide-charcoal-700 rounded-md border border-charcoal-700">
            {policy.coverage.map((c) => {
              const id = `${ids}-${c.role}`
              const missing = c.active_users - c.enrolled
              return (
                <li key={c.role} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5">
                  <label htmlFor={id} className="flex min-h-6 cursor-pointer items-start gap-3">
                    <input id={id} type="checkbox" className="mt-1 h-4 w-4 accent-accent-500" checked={selected.has(c.role)} onChange={() => toggle(c.role)} />
                    <span>
                      <span className="block text-sm capitalize text-slate-100">
                        {c.role}
                        {c.role === myRole && <span className="ml-2 text-xs normal-case text-slate-400">(your role)</span>}
                      </span>
                      <span className="block text-xs text-slate-400">{ROLE_HELP[c.role]}</span>
                    </span>
                  </label>
                  <span className="text-xs text-slate-300">
                    {c.active_users === 0 ? 'No active users' : `${c.enrolled} of ${c.active_users} have it on`}
                    {c.required && missing > 0 && <span className="ml-2 text-amber-300">{missing} must set it up</span>}
                  </span>
                </li>
              )
            })}
          </ul>
        </fieldset>
        {dirty && willBeAsked > 0 && (
          <p className="text-xs text-amber-300">
            Saving will send {willBeAsked} {willBeAsked === 1 ? 'person' : 'people'} to the setup screen.
          </p>
        )}
        {error && <ErrorState message={error} />}
        <div aria-live="polite" className="text-xs text-green-300">{saved}</div>
        <div className="flex gap-2">
          <Button type="submit" disabled={!dirty || busy}>{busy ? 'Saving…' : 'Save policy'}</Button>
          {dirty && (
            <Button variant="secondary" onClick={() => setSelected(new Set(policy.mfa_required_roles))}>
              Undo changes
            </Button>
          )}
        </div>
      </form>
    </Card>
  )
}
