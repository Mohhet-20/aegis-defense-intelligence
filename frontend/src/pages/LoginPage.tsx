import { useEffect, useId, useState, type FormEvent, type ReactNode } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/auth'
import { api, ApiError, type DemoInfo } from '../api/client'
import { Button, inputClass } from '../components/ui/Primitives'
import { ThemeToggle } from '../theme/ThemeToggle'
import { passkeyErrorMessage, passkeysSupported } from '../auth/webauthn'
import { clearIdleSignOut, wasIdleSignOut } from '../components/layout/idle'

// Optional link to the public source code (set at build time; hidden when empty).
const SOURCE_URL = (import.meta.env.VITE_SOURCE_URL as string | undefined) ?? ''

const HIGHLIGHTS: { title: string; body: string; icon: ReactNode }[] = [
  {
    title: 'Real object detection, measured honestly',
    body: 'YOLOX runs on your own photos and video. mAP@0.5 0.671 on 200 public COCO photographs, and every box waits for a person to confirm it.',
    icon: <path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2M9 9h6v6H9z" />,
  },
  {
    title: 'Investigations built from evidence',
    body: 'Hash-verified evidence, analyst-reviewed relationships and conflicts, versioned assessments and reproducible exports.',
    icon: <path d="M10 4h4l1 3h4v13H5V7h4zM9 13h6M9 16h4" />,
  },
  {
    title: 'Maps, timelines and fusion',
    body: 'Multi-source ingestion with provenance, geospatial and temporal correlation, sensor anomalies and 90+ catalogued metrics.',
    icon: <path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14" />,
  },
  {
    title: 'Security you can verify',
    body: 'Per-organization isolation on every request, two-factor sign-in, single-use refresh tokens and a hash-chained audit log anyone with access can verify.',
    icon: <path d="M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6zM9 12l2 2 4-4" />,
  },
]

export function LoginPage() {
  const { user, login, completeMfa, completePasskey, exploreDemo, loading } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [signedOutIdle] = useState(() => params.get('reason') === 'idle' || wasIdleSignOut())
  useEffect(() => clearIdleSignOut(), [])
  const [usernameOrEmail, setUsernameOrEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [demo, setDemo] = useState<DemoInfo | null>(null)
  // Set once the password is accepted for an account with two-factor authentication on.
  const [mfaToken, setMfaToken] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [passkeyOffered, setPasskeyOffered] = useState(false)
  const ids = useId()

  useEffect(() => {
    let active = true
    api.auth.demo().then((info) => { if (active) setDemo(info) }).catch(() => undefined)
    return () => { active = false }
  }, [])

  if (!loading && user) return <Navigate to="/" replace />

  async function signIn(identifier: string, secret: string) {
    setError(null)
    setSubmitting(true)
    try {
      const result = await login(identifier, secret)
      if (result.status === 'mfa_required') {
        setPassword('')
        setCode('')
        setPasskeyOffered(result.passkey && passkeysSupported())
        setMfaToken(result.mfaToken)
      } else navigate('/')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in right now.')
    } finally {
      setSubmitting(false)
    }
  }

  async function verifyCode(e: FormEvent) {
    e.preventDefault()
    if (!mfaToken) return
    setError(null)
    setSubmitting(true)
    try {
      await completeMfa(mfaToken, code)
      navigate('/')
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'Unable to check the code right now.'
      // An expired or revoked challenge cannot be retried: go back to the password step.
      if (err instanceof ApiError && /expired token|sign in again/i.test(message) && !/two-factor code/i.test(message)) {
        setMfaToken(null)
        setError('The sign-in step timed out. Enter your password again.')
      } else setError(message)
      setCode('')
    } finally {
      setSubmitting(false)
    }
  }

  async function verifyPasskey() {
    if (!mfaToken) return
    setError(null)
    setSubmitting(true)
    try {
      await completePasskey(mfaToken)
      navigate('/')
    } catch (err) {
      if (err instanceof ApiError) {
        if (/expired token|sign in again/i.test(err.message)) {
          setMfaToken(null)
          setError('The sign-in step timed out. Enter your password again.')
        } else setError(err.message)
      } else {
        const message = passkeyErrorMessage(err)
        setError(message ?? 'The passkey request was cancelled. Try again, or enter a code instead.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  async function startDemo() {
    setError(null)
    setSubmitting(true)
    try {
      await exploreDemo()
      navigate('/')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'The demo is not available right now.')
    } finally {
      setSubmitting(false)
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    void signIn(usernameOrEmail, password)
  }

  const demoPanel = demo?.enabled ? (
    <DemoAccess resetHours={demo.reset_hours ?? null} disabled={submitting} onStart={() => void startDemo()} />
  ) : null

  return (
    <div className="relative min-h-screen overflow-hidden bg-navy-950">
      {/* Quiet backdrop: a faint grid and a glow behind the hero. Decorative only. */}
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgba(148,163,184,0.06)_1px,transparent_1px),linear-gradient(to_bottom,rgba(148,163,184,0.06)_1px,transparent_1px)] bg-[size:44px_44px] [mask-image:radial-gradient(ellipse_at_30%_30%,black,transparent_70%)]" />
      <div aria-hidden className="pointer-events-none absolute -left-40 -top-40 h-[32rem] w-[32rem] rounded-full bg-accent-500/15 blur-3xl" />
      <div className="absolute right-4 top-4 z-10">
        <ThemeToggle />
      </div>

      <main className="relative mx-auto grid min-h-screen max-w-6xl items-center gap-10 px-5 py-10 lg:grid-cols-[1.25fr_1fr] lg:gap-16 lg:px-8">
        <section aria-labelledby={`${ids}-hero`} className="order-2 lg:order-1">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-md bg-accent-600 text-sm font-bold text-white shadow-lg shadow-accent-600/30">
              AE
            </div>
            <span className="text-lg font-semibold tracking-tight text-slate-100">AEGIS</span>
            <span className="ml-1 rounded-full border border-charcoal-600 px-2 py-0.5 text-[11px] font-medium text-slate-400">
              Open source · MIT
            </span>
          </div>
          <h1 id={`${ids}-hero`} className="mt-6 text-3xl font-semibold leading-tight tracking-tight text-slate-50 sm:text-4xl">
            Evidence-first intelligence analysis,{' '}
            <span className="bg-linear-to-r from-accent-400 to-sky-300 bg-clip-text text-transparent">with a person in the loop.</span>
          </h1>
          <p className="mt-4 max-w-xl text-base leading-relaxed text-slate-400">
            Ingest multi-source data, run a real object detector, build investigations from verified evidence and report on
            it -- in one full-stack platform where every model output is advisory and reviewed.
          </p>

          <ul className="mt-8 grid gap-4 sm:grid-cols-2">
            {HIGHLIGHTS.map((h) => (
              <li key={h.title} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/40 p-4">
                <svg aria-hidden viewBox="0 0 24 24" className="h-5 w-5 text-accent-400" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                  {h.icon}
                </svg>
                <h2 className="mt-2.5 text-sm font-semibold text-slate-100">{h.title}</h2>
                <p className="mt-1 text-[13px] leading-relaxed text-slate-400">{h.body}</p>
              </li>
            ))}
          </ul>

          <p className="mt-6 max-w-xl border-l-2 border-status-warning/70 pl-3 text-xs leading-relaxed text-slate-400">
            A software engineering and research demonstration of human-supervised decision support. No targeting,
            weapon-control or automated-action capability; demo data is synthetic and edge devices are simulated.
          </p>
          {SOURCE_URL && (
            <a href={SOURCE_URL} target="_blank" rel="noreferrer" className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-accent-400 underline-offset-4 hover:underline">
              Read the source and documentation <span aria-hidden>→</span>
            </a>
          )}
        </section>

        <div className="order-1 w-full max-w-md justify-self-center lg:order-2 lg:justify-self-end">
          <div className="flex flex-col rounded-xl border border-charcoal-600/70 bg-charcoal-800/80 p-6 shadow-2xl shadow-black/40 backdrop-blur sm:p-7">
            {/* One demo panel: first on phones (the quickest way in), below the form on wide screens. */}
            {demoPanel && (
              <div className="order-first mb-6 border-b border-charcoal-600/60 pb-6 lg:order-last lg:mb-0 lg:mt-6 lg:border-b-0 lg:border-t lg:pb-0 lg:pt-6">
                {demoPanel}
              </div>
            )}
            {mfaToken ? (
              <form onSubmit={verifyCode} className="space-y-4" aria-labelledby={`${ids}-mfa-title`}>
                <div>
                  <h2 id={`${ids}-mfa-title`} className="text-lg font-semibold text-slate-100">Two-factor check</h2>
                  <p className="mt-1 text-sm text-slate-400">
                    {passkeyOffered
                      ? 'Confirm with your passkey or security key, or enter a code from your authenticator app.'
                      : 'Enter the 6-digit code from your authenticator app, or one of your recovery codes.'}
                  </p>
                </div>
                {passkeyOffered && (
                  <div className="space-y-3">
                    <Button type="button" onClick={verifyPasskey} disabled={submitting}>
                      {submitting ? 'Waiting for your passkey…' : 'Use a passkey'}
                    </Button>
                    <p className="flex items-center gap-3 text-[11px] uppercase tracking-wide text-slate-500" aria-hidden="true">
                      <span className="h-px flex-1 bg-charcoal-600" />or enter a code<span className="h-px flex-1 bg-charcoal-600" />
                    </p>
                  </div>
                )}
                <div>
                  <label htmlFor={`${ids}-code`} className="mb-1 block text-xs font-medium text-slate-300">Code</label>
                  <input
                    id={`${ids}-code`}
                    className={inputClass + ' font-mono tracking-widest'}
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    autoComplete="one-time-code"
                    inputMode="text"
                    maxLength={32}
                    autoFocus={!passkeyOffered}
                    required
                  />
                </div>
                {error && (
                  <div role="alert" className="rounded-md border border-status-critical/30 bg-status-critical/10 px-3 py-2 text-xs text-red-300">
                    {error}
                  </div>
                )}
                <div className="flex items-center gap-3">
                  <Button type="submit" variant={passkeyOffered ? 'secondary' : 'primary'} disabled={submitting || code.trim().length < 6}>
                    {submitting ? 'Checking…' : 'Verify and sign in'}
                  </Button>
                  <button
                    type="button"
                    onClick={() => { setMfaToken(null); setError(null) }}
                    className="text-xs text-slate-400 underline-offset-4 hover:text-slate-200 hover:underline"
                  >
                    Back
                  </button>
                </div>
                <p className="text-[11px] leading-relaxed text-slate-500">
                  Lost your device and your recovery codes? An administrator can turn two-factor authentication off for your account.
                </p>
              </form>
            ) : (
            <>
            <h2 className="text-lg font-semibold text-slate-100">Sign in</h2>
            <p className="mb-5 mt-1 text-sm text-slate-400">Use the account your administrator gave you.</p>
            <form onSubmit={handleSubmit} className="space-y-4">
              {signedOutIdle && (
                <p role="status" className="rounded-md border border-charcoal-600 bg-charcoal-900/60 px-3 py-2 text-xs text-slate-300">
                  You were signed out after a period of inactivity. Sign in again to continue.
                </p>
              )}
              <div>
                <label htmlFor={`${ids}-user`} className="mb-1 block text-xs font-medium text-slate-300">Username or email</label>
                <input
                  id={`${ids}-user`}
                  className={inputClass}
                  value={usernameOrEmail}
                  onChange={(e) => setUsernameOrEmail(e.target.value)}
                  autoComplete="username"
                  autoFocus={!demo?.enabled}
                  required
                />
              </div>
              <div>
                <label htmlFor={`${ids}-pass`} className="mb-1 block text-xs font-medium text-slate-300">Password</label>
                <input
                  id={`${ids}-pass`}
                  type="password"
                  className={inputClass}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </div>
              {error && (
                <div role="alert" className="rounded-md border border-status-critical/30 bg-status-critical/10 px-3 py-2 text-xs text-red-300">
                  {error}
                </div>
              )}
              <Button type="submit" disabled={submitting}>
                {submitting ? 'Signing in…' : 'Sign in'}
              </Button>
            </form>
            </>
            )}
            {!demo?.enabled && import.meta.env.DEV && (
              <p className="mt-5 text-center text-[11px] text-slate-500">
                Development accounts (from scripts/seed.py): admin / analyst / investigator / viewer
              </p>
            )}
          </div>
        </div>
      </main>
    </div>
  )
}

function DemoAccess({ resetHours, disabled, onStart }: { resetHours: number | null; disabled: boolean; onStart: () => void }) {
  return (
    <section aria-label="Live demo">
      <h2 className="text-sm font-semibold text-slate-100">New to AEGIS?</h2>
      <p className="mt-1 text-xs leading-relaxed text-slate-400">
        Explore the platform as a guest analyst: ingest data, run the object detector on your own photos and build
        assessments. No sign-up. Synthetic data only{resetHours ? `; it resets every ${resetHours} h` : ''}.
      </p>
      <button
        type="button"
        disabled={disabled}
        onClick={onStart}
        className="mt-3 w-full rounded-md bg-accent-600 px-3 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent-600/25 transition hover:bg-accent-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-400 disabled:opacity-50"
      >
        Explore the live demo
      </button>
    </section>
  )
}
