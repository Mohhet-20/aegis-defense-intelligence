import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { NotificationOption } from '../../types/api'

/** Lets you turn off background investigation notices. Personal and security notices stay on. */
export function NotificationSettings() {
  const [options, setOptions] = useState<NotificationOption[] | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const [open, setOpen] = useState(false)

  // Loaded when first opened, so the notifications list is not slowed by a request most visits never need.
  useEffect(() => {
    if (!open || options) return
    let live = true
    api.notifications.preferences().then(
      (p) => live && setOptions(p.options),
      () => live && setStatus('Could not load your notification settings.'),
    )
    return () => {
      live = false
    }
  }, [open, options])

  const toggle = (kind: string, receive: boolean) => {
    if (!options) return
    const before = options
    const next = options.map((o) => (o.kind === kind ? { ...o, muted: !receive } : o))
    setOptions(next)
    setBusy(true)
    setStatus(null)
    api.notifications
      .updatePreferences(next.filter((o) => o.muted).map((o) => o.kind))
      .then(
        (p) => {
          setOptions(p.options)
          setStatus('Saved.')
        },
        () => {
          setOptions(before)
          setStatus('Could not save. Your previous settings are kept.')
        },
      )
      .finally(() => setBusy(false))
  }

  return (
    <details
      className="mt-6 rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3"
      onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}
    >
      <summary className="cursor-pointer text-sm font-medium text-slate-200">Notification settings</summary>
      <fieldset className="mt-3" disabled={busy || !options}>
        <legend className="mb-2 text-xs text-slate-400">
          Choose which background updates you receive. Mentions, questions put to you, assignments, review requests and
          account-security notices are always delivered. Pause a watchlist to stop its matches.
        </legend>
        {options?.map((o) => (
          <label key={o.kind} className="flex cursor-pointer items-start gap-2 py-1.5">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 accent-accent-500"
              checked={!o.muted}
              onChange={(e) => toggle(o.kind, e.target.checked)}
            />
            <span>
              <span className="block text-sm text-slate-200">{o.label}</span>
              <span className="block text-xs text-slate-400">{o.description}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <p role="status" className="mt-1 min-h-4 text-xs text-slate-400">{status}</p>
    </details>
  )
}
