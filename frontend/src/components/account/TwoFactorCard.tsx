import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { encode } from 'uqr'
import { api, ApiError } from '../../api/client'
import { Button, Card, ErrorState, Field, inputClass, Spinner } from '../ui/Primitives'
import type { MfaStatus } from '../../types/api'

const errorMessage = (e: unknown, fallback: string) => (e instanceof ApiError || e instanceof Error ? e.message : fallback)

/** A QR code drawn as SVG rectangles from the encoded module matrix (no HTML injection). */
export function QrCode({ value, label, size = 176 }: { value: string; label: string; size?: number }) {
  const { data } = encode(value, { ecc: 'M', border: 2 })
  const n = data.length
  const path = data
    .flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : '')))
    .join('')
  return (
    <svg role="img" aria-label={label} width={size} height={size} viewBox={`0 0 ${n} ${n}`} shapeRendering="crispEdges" className="rounded-md">
      <rect width={n} height={n} fill="#ffffff" />
      <path d={path} fill="#0a0e17" />
    </svg>
  )
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [copied, setCopied] = useState(false)
  const text = `AEGIS recovery codes (each works once)\n\n${codes.join('\n')}\n`
  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: 'aegis-recovery-codes.txt' })
    a.click()
    URL.revokeObjectURL(url)
  }
  return (
    <div className="space-y-3">
      <div role="status" className="rounded-md border border-status-warning/30 bg-status-warning/10 px-4 py-3 text-sm text-status-warning">
        Save these recovery codes somewhere safe now. Each one signs you in once if you lose your authenticator. They
        will not be shown again.
      </div>
      <ul aria-label="Recovery codes" className="grid max-w-md grid-cols-2 gap-x-6 gap-y-1 rounded-md border border-charcoal-600 bg-charcoal-900 p-4 font-mono text-sm text-slate-100">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          onClick={() =>
            navigator.clipboard.writeText(text).then(
              () => setCopied(true),
              () => setCopied(false),
            )
          }
        >
          {copied ? 'Copied' : 'Copy'}
        </Button>
        <Button variant="secondary" onClick={download}>
          Download .txt
        </Button>
        <Button onClick={onDone}>I have saved them</Button>
      </div>
    </div>
  )
}

type Mode = 'idle' | 'password' | 'scan' | 'codes' | 'disable' | 'regenerate'

/** Two-factor authentication: status, guided enrolment, recovery codes and turning it off.
 *  `onEnabled` runs once the user has turned it on and confirmed they saved the recovery codes. */
export function TwoFactorCard({ onEnabled, onStatus }: { onEnabled?: () => void; onStatus?: (s: MfaStatus) => void } = {}) {
  const ids = useId()
  const [justEnabled, setJustEnabled] = useState(false)
  const [status, setStatus] = useState<MfaStatus | null>(null)
  const [mode, setMode] = useState<Mode>('idle')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const onStatusRef = useRef(onStatus)
  useEffect(() => {
    onStatusRef.current = onStatus
  }, [onStatus])
  const load = useCallback(() => {
    api.auth.mfaStatus().then(
      (s) => {
        setStatus(s)
        onStatusRef.current?.(s)
      },
      (e) => setError(errorMessage(e, 'Could not load two-factor status.')),
    )
  }, [])
  useEffect(load, [load])

  const reset = (next: Mode = 'idle') => {
    setMode(next)
    setPassword('')
    setCode('')
    setError(null)
  }

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (e) {
      setError(errorMessage(e, fallback))
      setCode('')
    } finally {
      setBusy(false)
    }
  }

  const startSetup = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      setSetup(await api.auth.mfaSetup(password))
      reset('scan')
    }, 'Could not start the setup.')
  }

  const confirm = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      const r = await api.auth.mfaEnable(code)
      setSetup(null)
      setCodes(r.recovery_codes)
      setJustEnabled(true)
      reset('codes')
      load()
    }, 'That code did not work.')
  }

  const confirmed = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      if (mode === 'disable') {
        await api.auth.mfaDisable(password, code)
        reset()
      } else {
        const r = await api.auth.mfaRecoveryCodes(password, code)
        setCodes(r.recovery_codes)
        reset('codes')
      }
      load()
    }, 'That did not work.')
  }

  const codeField = (
    <Field label="Code from your authenticator app">
      <input
        className={inputClass + ' max-w-48 font-mono tracking-widest'}
        value={code}
        onChange={(e) => setCode(e.target.value)}
        autoComplete="one-time-code"
        inputMode="numeric"
        maxLength={32}
        required
        autoFocus
      />
    </Field>
  )
  const passwordField = (
    <Field label="Confirm with your password">
      <input type="password" autoComplete="current-password" required className={inputClass + ' max-w-sm'} value={password} onChange={(e) => setPassword(e.target.value)} />
    </Field>
  )

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 id={`${ids}-title`} className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Two-factor authentication
        </h3>
        {status && (
          <span
            className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
              status.enabled ? 'border-status-good/40 bg-status-good/10 text-green-300' : 'border-charcoal-600 text-slate-400'
            }`}
          >
            <span aria-hidden="true">{status.enabled ? '● ' : '○ '}</span>
            {status.enabled ? 'On' : 'Off'}
          </span>
        )}
      </div>
      {!status && !error && <Spinner />}

      {mode === 'codes' && codes ? (
        <RecoveryCodes
          codes={codes}
          onDone={() => {
            setCodes(null)
            reset()
            if (justEnabled) {
              setJustEnabled(false)
              onEnabled?.()
            }
          }}
        />
      ) : mode === 'scan' && setup ? (
        <form onSubmit={confirm} className="space-y-4" aria-labelledby={`${ids}-title`}>
          <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-300">
            <li>Open an authenticator app (for example Aegis Authenticator, Google Authenticator, 1Password or Bitwarden).</li>
            <li>Scan this code, or type the key below.</li>
            <li>Enter the 6-digit code the app shows to finish.</li>
          </ol>
          <div className="flex flex-wrap items-start gap-5">
            <QrCode value={setup.otpauth_uri} label="QR code for your authenticator app" />
            <div className="min-w-0 space-y-1">
              <div className="text-xs text-slate-500">Setup key</div>
              <code className="block break-all rounded-md bg-charcoal-900 px-3 py-2 font-mono text-sm tracking-wider text-slate-100">
                {setup.secret.match(/.{1,4}/g)?.join(' ')}
              </code>
              <div className="text-[11px] text-slate-500">Time-based, 6 digits, 30 seconds.</div>
            </div>
          </div>
          {codeField}
          {error && <ErrorState message={error} />}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy || code.trim().length < 6}>{busy ? 'Checking…' : 'Turn on'}</Button>
            <Button variant="secondary" onClick={() => { setSetup(null); reset() }}>Cancel</Button>
          </div>
        </form>
      ) : mode === 'password' ? (
        <form onSubmit={startSetup} className="space-y-3">
          <p className="text-sm text-slate-400">Confirm your password to start.</p>
          {passwordField}
          {error && <ErrorState message={error} />}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy || !password}>{busy ? 'Starting…' : 'Continue'}</Button>
            <Button variant="secondary" onClick={() => reset()}>Cancel</Button>
          </div>
        </form>
      ) : mode === 'disable' || mode === 'regenerate' ? (
        <form onSubmit={confirmed} className="space-y-3">
          <p className="text-sm text-slate-400">
            {mode === 'disable'
              ? `Turning two-factor authentication off means your password alone signs you in.${status?.passkeys ? ` Your ${status.passkeys === 1 ? 'passkey is' : `${status.passkeys} passkeys are`} removed too.` : ''}`
              : 'New recovery codes replace all of your current ones.'}{' '}
            A recovery code also works in place of the authenticator code.
          </p>
          {passwordField}
          {codeField}
          {error && <ErrorState message={error} />}
          <div className="flex gap-2">
            <Button type="submit" variant={mode === 'disable' ? 'danger' : 'primary'} disabled={busy || !password || code.trim().length < 6}>
              {mode === 'disable' ? 'Turn off' : 'Create new codes'}
            </Button>
            <Button variant="secondary" onClick={() => reset()}>Cancel</Button>
          </div>
        </form>
      ) : status?.enabled ? (
        <div className="space-y-3">
          <p className="text-sm text-slate-300">
            Signing in needs your password and a code from your authenticator app (or a passkey, once you add one below)
            {status.enabled_at ? ` (on since ${new Date(status.enabled_at).toLocaleDateString()})` : ''}.
          </p>
          <p className={`text-sm ${status.recovery_codes_remaining <= 2 ? 'text-status-warning' : 'text-slate-400'}`}>
            {status.recovery_codes_remaining} of 10 recovery codes left
            {status.recovery_codes_remaining <= 2 ? ' -- create new ones soon.' : '.'}
          </p>
          {error && <ErrorState message={error} />}
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => reset('regenerate')}>New recovery codes</Button>
            <Button variant="danger" onClick={() => reset('disable')}>Turn off</Button>
          </div>
        </div>
      ) : status ? (
        <div className="space-y-3">
          <p className="text-sm text-slate-400">
            Add a second step to signing in: a 6-digit code from an authenticator app on your phone. Someone who learns your
            password still cannot sign in without it.
          </p>
          {error && <ErrorState message={error} />}
          <Button onClick={() => reset('password')}>Set up two-factor authentication</Button>
        </div>
      ) : (
        error && <ErrorState message={error} />
      )}
    </Card>
  )
}
