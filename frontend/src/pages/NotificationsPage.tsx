import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { AppNotification } from '../types/api'
import { Button, EmptyState, ErrorState, PageHeader, Spinner } from '../components/ui/Primitives'
import { NotificationSettings } from '../components/notifications/NotificationSettings'
import { NOTIFICATIONS_CHANGED, isCollaborationNotice, isSecurityNotice, relativeTime } from '../components/notifications/relativeTime'

type Category = '' | 'watchlist' | 'investigation' | 'security'
const CATEGORIES: { key: Category; label: string }[] = [
  { key: '', label: 'All' },
  { key: 'investigation', label: 'Investigations' },
  { key: 'watchlist', label: 'Watchlists' },
  { key: 'security', label: 'Account security' },
]

/** The caller's notifications, newest first (the server keeps the latest 500). */
export function NotificationsPage() {
  const [items, setItems] = useState<AppNotification[] | null>(null)
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [category, setCategory] = useState<Category>('')
  const [error, setError] = useState<string | null>(null)

  // Only the latest request may update the list: switching filters quickly must not let a slower,
  // earlier answer overwrite the one for the filter now selected.
  const latest = useRef(0)
  const load = useCallback(() => {
    const ticket = ++latest.current
    setError(null)
    api.notifications.list(unreadOnly, 100, category || undefined).then(
      (list) => ticket === latest.current && setItems(list),
      (e) => ticket === latest.current && setError((e as Error).message),
    )
  }, [unreadOnly, category])
  useEffect(load, [load])

  const changed = () => window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))

  const markRead = async (n: AppNotification) => {
    if (n.read_at) return
    await api.notifications.markRead(n.id).catch(() => undefined)
    setItems((list) => list?.map((x) => (x.id === n.id ? { ...x, read_at: new Date().toISOString() } : x)) ?? null)
    changed()
  }

  const readAll = async () => {
    try {
      await api.notifications.markAllRead()
      changed()
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const unread = items?.filter((n) => !n.read_at).length ?? 0
  return (
    <div>
      <PageHeader
        title="Notifications"
        description={
          <>
            Raised in this application when new events match one of your <Link to="/watchlists" className="text-accent-400">watchlists</Link>, when someone mentions you, asks you a review question, assigns you or adds you to an investigation, when a case you work on or follow changes status or gets a new note, and about your own account: a sign-in from a new browser, a password or two-factor change. Nothing is sent by e-mail.
          </>
        }
        actions={unread > 0 ? <Button variant="secondary" onClick={readAll}>Mark all as read</Button> : undefined}
      />
      <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-3">
        <div role="group" aria-label="Show" className="flex flex-wrap gap-1">
          {CATEGORIES.map((c) => (
            <button
              key={c.key}
              type="button"
              aria-pressed={category === c.key}
              onClick={() => setCategory(c.key)}
              className={`min-h-7 rounded-md px-2.5 text-xs font-medium ${
                category === c.key ? 'bg-accent-500/15 text-accent-400' : 'bg-charcoal-800 text-slate-400 hover:bg-charcoal-700'
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>
        <label className="inline-flex min-h-6 cursor-pointer items-center gap-2 text-sm text-slate-300">
          <input type="checkbox" className="h-4 w-4 accent-accent-500" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
          Unread only
        </label>
      </div>
      {error && <ErrorState message={error} />}
      {!items && !error && <Spinner />}
      {items && items.length === 0 && <EmptyState message={unreadOnly ? 'No unread notifications.' : category ? 'No notifications of this kind.' : 'No notifications yet.'} />}
      {items && items.length > 0 && (
        <div className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60">
          <ul className="divide-y divide-charcoal-700">
            {items.map((n) => (
              <li key={n.id} className="flex items-start gap-3 px-4 py-3">
                <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read_at ? 'bg-transparent' : 'bg-accent-500'}`} />
                <div className="min-w-0 flex-1">
                  <Link to={n.link} onClick={() => markRead(n)} className={`inline-block text-sm ${n.read_at ? 'text-slate-300' : 'font-medium text-slate-100'} hover:underline`}>
                    {!n.read_at && <><span className="sr-only">Unread:</span>{' '}</>}
                    {n.title}
                  </Link>
                  {isSecurityNotice(n.kind) && (
                    <span className="ml-2 inline-block rounded-sm border border-status-warning/40 px-1.5 text-[11px] font-medium text-status-warning">
                      Account security
                    </span>
                  )}
                  {isCollaborationNotice(n.kind) && (
                    <span className="ml-2 inline-block rounded-sm border border-accent-500/40 px-1.5 text-[11px] font-medium text-accent-400">
                      Investigation
                    </span>
                  )}
                  {n.body && (
                    <div className={`text-xs text-slate-400 ${isSecurityNotice(n.kind) || isCollaborationNotice(n.kind) ? 'whitespace-pre-line' : 'truncate'}`}>{n.body}</div>
                  )}
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <time dateTime={n.created_at} title={new Date(n.created_at).toLocaleString()} className="text-xs text-slate-400">
                    {relativeTime(n.created_at)}
                  </time>
                  {!n.read_at && (
                    <button type="button" onClick={() => markRead(n)} className="min-h-6 text-xs text-accent-400 hover:underline">
                      Mark read
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      <NotificationSettings />
    </div>
  )
}
