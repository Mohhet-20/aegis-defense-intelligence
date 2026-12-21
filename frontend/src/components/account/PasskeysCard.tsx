import { useCallback, useEffect, useId, useState, type FormEvent } from 'react'
import { api, ApiError } from '../../api/client'
import { createPasskey, passkeyErrorMessage, passkeysSupported } from '../../auth/webauthn'
import type { Passkey } from '../../types/api'
import { describeUserAgent } from './userAgent'
import { Button, Card, ErrorState, Field, inputClass, Spinner } from '../ui/Primitives'

type Mode = { kind: 'idle' } | { kind: 'add' } | { kind: 'rename'; key: Passkey } | { kind: 'remove'; key: Passkey }

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : 'never')

/** Passkeys and security keys: a faster, phishing-resistant way to finish signing in, added
 *  alongside the authenticator app (which, with the recovery codes, stays the fallback). */
export function PasskeysCard({ mfaOn }: { mfaOn: boolean | null }) {
  const ids = useId()
  const [keys, setKeys] = useState<Passkey[] | null>(null)
  const [mode, setMode] = useState<Mode>({ kind: 'idle' })
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const supported = passkeysSupported()

  const load = useCallback(() => {
    api.auth.passkeys.list().then(setKeys, () => setKeys([]))
  }, [])
  useEffect(() => {
    if (mfaOn !== null) load()
  }, [mfaOn, load])

  const start = (next: Mode) => {
    setMode(next)
    setPassword('')
    setError(null)
    setNotice(null)
    setName(next.kind === 'rename' ? next.key.name : next.kind === 'add' ? describeUserAgent(navigator.userAgent) : '')
  }

  async function run(action: () => Promise<string | null>) {
    setBusy(true)
    setError(null)
    try {
      const done = await action()
      if (done !== null) {
        setNotice(done)
        setMode({ kind: 'idle' })
        load()
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : (passkeyErrorMessage(e) ?? 'Cancelled: no passkey was added.'))
    } finally {
      setBusy(false)
      setPassword('')
    }
  }

  const add = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      const { challenge_id, options } = await api.auth.passkeys.options(password)
      const credential = await createPasskey(options)
      const created = await api.auth.passkeys.add(challenge_id, credential, name)
      return `Added “${created.name}”. Use it the next time you sign in.`
    })
  }
  const rename = (e: FormEvent, key: Passkey) => {
    e.preventDefault()
    void run(async () => `Renamed to “${(await api.auth.passkeys.rename(key.id, name)).name}”.`)
  }
  const remove = (e: FormEvent, key: Passkey) => {
    e.preventDefault()
    void run(async () => {
      await api.auth.passkeys.remove(key.id, password)
      return `Removed “${key.name}”.`
    })
  }

  const passwordField = (
    <Field label="Confirm with your password">
      <input type="password" autoComplete="current-password" required className={inputClass + ' max-w-sm'} value={password} onChange={(e) => setPassword(e.target.value)} />
    </Field>
  )
  const cancel = (
    <button type="button" onClick={() => start({ kind: 'idle' })} className="min-h-6 text-xs text-slate-400 underline-offset-4 hover:text-slate-200 hover:underline">
      Cancel
    </button>
  )

  return (
    <Card>
      <h3 id={`${ids}-title`} className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Passkeys and security keys
      </h3>
      <p className="mb-3 text-sm text-slate-400">
        Finish signing in with your fingerprint, face, device PIN or a security key instead of typing a code. A passkey only
        works on this site, so a look-alike page cannot capture it.
      </p>
      {mfaOn === null && <Spinner />}
      {mfaOn === false && (
        <p className="text-sm text-slate-400">Turn on two-factor authentication above first: a passkey is added alongside your authenticator app.</p>
      )}
      {mfaOn && !supported && <p className="text-sm text-slate-400">This browser does not support passkeys.</p>}
      {notice && (
        <p role="status" className="mb-3 rounded-md border border-status-good/30 bg-status-good/10 px-3 py-2 text-sm text-status-good">
          {notice}
        </p>
      )}
      {error && <div className="mb-3"><ErrorState message={error} /></div>}

      {mfaOn && keys === null && <Spinner />}
      {mfaOn && keys && keys.length > 0 && (
        <ul aria-label="Your passkeys" className="mb-4 divide-y divide-charcoal-700 rounded-md border border-charcoal-600">
          {keys.map((k) => (
            <li key={k.id} className="px-3 py-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <span className="text-sm font-medium text-slate-100">{k.name}</span>
                  {k.backed_up && <span className="ml-2 text-[11px] text-slate-400">synced passkey</span>}
                  <div className="text-xs text-slate-400">Added {when(k.created_at)} · last used {when(k.last_used_at)}</div>
                </div>
                {mode.kind === 'idle' && (
                  <div className="flex gap-3">
                    <button type="button" onClick={() => start({ kind: 'rename', key: k })} className="min-h-6 text-xs text-accent-400 hover:underline" aria-label={`Rename ${k.name}`}>
                      Rename
                    </button>
                    <button type="button" onClick={() => start({ kind: 'remove', key: k })} className="min-h-6 text-xs text-status-critical hover:underline" aria-label={`Remove ${k.name}`}>
                      Remove
                    </button>
                  </div>
                )}
              </div>
              {mode.kind === 'rename' && mode.key.id === k.id && (
                <form onSubmit={(e) => rename(e, k)} className="mt-3 flex flex-wrap items-end gap-3" aria-label={`Rename ${k.name}`}>
                  <Field label="New name">
                    <input className={inputClass + ' max-w-xs'} value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} autoFocus />
                  </Field>
                  <Button type="submit" disabled={busy || !name.trim()}>Save</Button>
                  {cancel}
                </form>
              )}
              {mode.kind === 'remove' && mode.key.id === k.id && (
                <form onSubmit={(e) => remove(e, k)} className="mt-3 space-y-3" aria-label={`Remove ${k.name}`}>
                  <p className="text-sm text-slate-300">Your authenticator app keeps working after this passkey is removed.</p>
                  {passwordField}
                  <div className="flex items-center gap-3">
                    <Button type="submit" variant="danger" disabled={busy || !password}>{busy ? 'Removing…' : 'Remove passkey'}</Button>
                    {cancel}
                  </div>
                </form>
              )}
            </li>
          ))}
        </ul>
      )}
      {mfaOn && keys && keys.length === 0 && mode.kind !== 'add' && <p className="mb-3 text-sm text-slate-400">No passkeys yet.</p>}

      {mfaOn && supported && keys && mode.kind === 'idle' && (
        <Button variant="secondary" onClick={() => start({ kind: 'add' })}>Add a passkey</Button>
      )}
      {mfaOn && mode.kind === 'add' && (
        <form onSubmit={add} className="space-y-3" aria-label="Add a passkey">
          <Field label="Name (to tell your passkeys apart)">
            <input className={inputClass + ' max-w-xs'} value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} />
          </Field>
          {passwordField}
          <p className="text-xs text-slate-400">Your browser will then ask you to confirm with this device or a security key.</p>
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={busy || !password || !name.trim()}>{busy ? 'Waiting for your device…' : 'Continue'}</Button>
            {cancel}
          </div>
        </form>
      )}
    </Card>
  )
}
