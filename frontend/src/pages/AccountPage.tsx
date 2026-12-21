import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError, setAccessToken } from '../api/client'
import { Button, Card, ErrorState, Field, inputClass, PageHeader, Spinner } from '../components/ui/Primitives'
import { useAuth } from '../context/auth'
import type { AuthSession } from '../types/api'
import { describeUserAgent } from '../components/account/userAgent'
import { TwoFactorCard } from '../components/account/TwoFactorCard'
import { PasskeysCard } from '../components/account/PasskeysCard'

function when(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? 'unknown' : d.toLocaleString()
}

function errorMessage(e: unknown, fallback: string): string {
  return e instanceof ApiError || e instanceof Error ? e.message : fallback
}

function SessionsCard() {
  const navigate = useNavigate()
  const { logout } = useAuth()
  const [sessions, setSessions] = useState<AuthSession[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.auth
      .sessions()
      .then((s) => {
        setSessions(s)
        setError(null)
      })
      .catch((e) => setError(errorMessage(e, 'Could not load sessions.')))
  }, [])
  useEffect(load, [load])

  async function revoke(id: string) {
    setBusy(true)
    try {
      await api.auth.revokeSession(id)
      load()
    } catch (e) {
      setError(errorMessage(e, 'Could not sign out that session.'))
    } finally {
      setBusy(false)
    }
  }

  async function revokeAll() {
    if (!window.confirm('Sign out of every session, including this one?')) return
    setBusy(true)
    try {
      await api.auth.revokeAllSessions()
      logout()
      navigate('/login')
    } catch (e) {
      setError(errorMessage(e, 'Could not sign out everywhere.'))
      setBusy(false)
    }
  }

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Active sessions</h3>
        {sessions && sessions.length > 0 && (
          <Button variant="danger" onClick={revokeAll} disabled={busy}>
            Sign out everywhere
          </Button>
        )}
      </div>
      <p className="mb-3 text-xs text-slate-500">
        Each sign-in is a separate session. Refresh tokens are single-use: if a copied token is ever replayed, that
        session is ended automatically. Sign out any session you do not recognise.
      </p>
      {error && <ErrorState message={error} />}
      {!sessions && !error && <Spinner />}
      {sessions && sessions.length === 0 && <div className="text-sm text-slate-500">No active sessions.</div>}
      {sessions && sessions.length > 0 && (
        <ul className="divide-y divide-charcoal-700/60">
          {sessions.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
              <div className="min-w-0">
                <div className="text-sm text-slate-100" title={s.user_agent ?? undefined}>
                  {describeUserAgent(s.user_agent)}
                  {s.current && (
                    <span className="ml-2 rounded-sm bg-accent-500/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-accent-400">
                      This session
                    </span>
                  )}
                </div>
                <div className="text-xs text-slate-500">
                  Signed in {when(s.created_at)} · last active {when(s.last_used_at)}
                </div>
              </div>
              {!s.current && (
                <Button variant="secondary" onClick={() => revoke(s.id)} disabled={busy}>
                  Sign out
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function ChangePasswordCard() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setDone(false)
    if (next !== confirm) {
      setError('The new passwords do not match.')
      return
    }
    setBusy(true)
    try {
      const tokens = await api.auth.changePassword(current, next)
      setAccessToken(tokens.access_token)
      setCurrent('')
      setNext('')
      setConfirm('')
      setDone(true)
    } catch (err) {
      setError(errorMessage(err, 'Password change failed.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Change password</h3>
      <form onSubmit={submit} className="grid max-w-md gap-3">
        <Field label="Current password">
          <input type="password" autoComplete="current-password" required className={inputClass} value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field label="New password">
          <input type="password" autoComplete="new-password" required className={inputClass} value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Field label="Repeat new password">
          <input type="password" autoComplete="new-password" required className={inputClass} value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </Field>
        {error && <ErrorState message={error} />}
        {done && (
          <div role="status" className="rounded-md border border-status-good/30 bg-status-good/10 px-4 py-3 text-sm text-status-good">
            Password changed. Every other session has been signed out.
          </div>
        )}
        <div>
          <Button type="submit" disabled={busy || !current || !next || !confirm}>
            {busy ? 'Changing…' : 'Change password'}
          </Button>
        </div>
      </form>
    </Card>
  )
}

/** The signed-in person's own account: profile, password and sessions. */
export function AccountPage() {
  const { user } = useAuth()
  const [mfaOn, setMfaOn] = useState<boolean | null>(null)
  const onMfaStatus = useCallback((s: { enabled: boolean }) => setMfaOn(s.enabled), [])
  if (!user) return <Spinner />
  return (
    <div>
      <PageHeader title="Account" description="Your profile, password, two-factor authentication, passkeys and the places you are signed in." />
      <div className="space-y-5">
        <Card>
          <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm md:grid-cols-2">
            {[
              ['Name', user.display_name],
              ['Username', user.username],
              ['Email', user.email],
              ['Role', user.role.charAt(0).toUpperCase() + user.role.slice(1)],
              ['Last sign-in', user.last_login_at ? when(user.last_login_at) : 'not recorded'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3 border-b border-charcoal-700/50 py-1.5">
                <dt className="text-slate-500">{k}</dt>
                <dd className="text-slate-200">{v}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <ChangePasswordCard />
        <TwoFactorCard onStatus={onMfaStatus} />
        <PasskeysCard mfaOn={mfaOn} />
        <SessionsCard />
      </div>
    </div>
  )
}
