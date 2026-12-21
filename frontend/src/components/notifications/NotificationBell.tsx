import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { AppNotification } from '../../types/api'
import { NOTIFICATIONS_CHANGED, isCollaborationNotice, isSecurityNotice, relativeTime } from './relativeTime'

const POLL_MS = 60_000
const SHOWN = 8

/** Header bell: unread count, and a popover with the newest notifications. The count is
 *  polled once a minute while the tab is visible, and refreshed on focus. */
export function NotificationBell() {
  const navigate = useNavigate()
  const panelId = useId()
  const [unread, setUnread] = useState(0)
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<AppNotification[] | null>(null)
  const [failed, setFailed] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)

  const refreshCount = useCallback(() => {
    api.notifications.unreadCount().then((r) => setUnread(r.unread), () => undefined)
  }, [])

  useEffect(() => {
    refreshCount()
    const tick = window.setInterval(() => {
      if (document.visibilityState === 'visible') refreshCount()
    }, POLL_MS)
    const onFocus = () => refreshCount()
    window.addEventListener('focus', onFocus)
    window.addEventListener(NOTIFICATIONS_CHANGED, refreshCount)
    return () => {
      window.clearInterval(tick)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener(NOTIFICATIONS_CHANGED, refreshCount)
    }
  }, [refreshCount])

  useEffect(() => {
    if (!open) return
    setFailed(false)
    api.notifications.list(false, SHOWN).then(setItems, () => setFailed(true))
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false)
        button.current?.focus()
      }
    }
    const onDown = (e: MouseEvent) => {
      if (!panel.current?.contains(e.target as Node) && !button.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onDown)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onDown)
    }
  }, [open])

  const openItem = async (n: AppNotification) => {
    setOpen(false)
    if (!n.read_at) {
      setUnread((u) => Math.max(0, u - 1))
      api.notifications.markRead(n.id).catch(() => undefined)
    }
    navigate(n.link)
  }

  const readAll = async () => {
    await api.notifications.markAllRead().catch(() => undefined)
    setUnread(0)
    setItems((list) => list?.map((n) => ({ ...n, read_at: n.read_at ?? new Date().toISOString() })) ?? null)
  }

  const label = unread ? `Notifications, ${unread} unread` : 'Notifications'
  return (
    <div className="relative">
      <button
        ref={button}
        type="button"
        aria-label={label}
        title={label}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((o) => !o)}
        className="relative inline-flex h-8 w-8 items-center justify-center rounded-md border border-charcoal-600 text-slate-400 hover:border-slate-500 hover:text-slate-200 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-accent-500"
      >
        <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 8a5 5 0 0 1 10 0c0 4 1.5 5.5 1.5 5.5h-13S5 12 5 8Z" />
          <path d="M8.5 16.5a1.6 1.6 0 0 0 3 0" />
        </svg>
        {unread > 0 && (
          <span aria-hidden="true" className="absolute -right-1.5 -top-1.5 min-w-4 rounded-full bg-red-600 px-1 text-center text-[10px] font-semibold leading-4 text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && (
        <div
          ref={panel}
          id={panelId}
          role="region"
          aria-label="Recent notifications"
          className="absolute right-0 z-50 mt-2 w-80 max-w-[calc(100vw-2rem)] overflow-hidden rounded-lg border border-charcoal-600 bg-charcoal-800 shadow-2xl shadow-black/40"
        >
          <div className="flex items-center justify-between border-b border-charcoal-700 px-4 py-2.5">
            <span className="text-sm font-semibold text-slate-100">Notifications</span>
            {unread > 0 && (
              <button type="button" onClick={readAll} className="min-h-6 text-xs text-accent-400 hover:underline">
                Mark all as read
              </button>
            )}
          </div>
          {failed ? (
            <p className="px-4 py-4 text-sm text-red-300">Could not load notifications.</p>
          ) : items === null ? (
            <p className="px-4 py-4 text-sm text-slate-400">Loading…</p>
          ) : items.length === 0 ? (
            <p className="px-4 py-4 text-sm text-slate-400">
              Nothing yet. Follow events with a <Link to="/watchlists" onClick={() => setOpen(false)} className="text-accent-400">watchlist</Link>.
            </p>
          ) : (
            <ul className="max-h-96 overflow-y-auto">
              {items.map((n) => (
                <li key={n.id} className="border-b border-charcoal-700 last:border-b-0">
                  <button
                    type="button"
                    onClick={() => openItem(n)}
                    className="flex w-full gap-3 px-4 py-2.5 text-left hover:bg-charcoal-700/60 focus:outline-hidden focus-visible:bg-charcoal-700/60">
                    <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read_at ? 'bg-transparent' : 'bg-accent-500'}`} />
                    <span className="min-w-0">
                      {/* The name is the visible text (WCAG 2.5.3), with real spaces between the parts so it
                          does not read as one run-on word; "Unread:" is added for screen readers only. */}
                      {!n.read_at && <span className="sr-only">Unread:</span>}{' '}
                      <span className={`block text-sm ${n.read_at ? 'text-slate-300' : 'font-medium text-slate-100'}`}>
                        {n.title}
                      </span>{' '}
                      {n.body && <><span className={`block text-xs text-slate-400 ${isSecurityNotice(n.kind) || isCollaborationNotice(n.kind) ? 'line-clamp-2' : 'truncate'}`}>{n.body}</span>{' '}</>}
                      <span className="block text-[11px] text-slate-400">{relativeTime(n.created_at)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="border-t border-charcoal-700 px-4 py-2">
            <Link to="/notifications" onClick={() => setOpen(false)} className="inline-flex min-h-6 items-center text-xs text-accent-400">
              All notifications
            </Link>
          </div>
        </div>
      )}
    </div>
  )
}
