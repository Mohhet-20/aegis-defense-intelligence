import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { DataSource, Watchlist } from '../types/api'
import { Button, EmptyState, ErrorState, PageHeader, Spinner } from '../components/ui/Primitives'
import { WatchlistForm } from '../components/watchlists/WatchlistForm'
import { describeConditions } from '../components/watchlists/watchlistFormat'
import { relativeTime } from '../components/notifications/relativeTime'

/** The caller's watchlists: saved event filters that raise in-app notifications. */
export function WatchlistsPage() {
  const [lists, setLists] = useState<Watchlist[] | null>(null)
  const [sources, setSources] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState<Watchlist | 'new' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(() => {
    api.watchlists.list().then(setLists, (e) => setError((e as Error).message))
  }, [])
  useEffect(() => {
    load()
    api.sources.list(1, 100).then(
      (p) => setSources(Object.fromEntries(p.items.map((s: DataSource) => [s.id, s.name]))),
      () => undefined,
    )
  }, [load])

  const remove = async (w: Watchlist) => {
    if (!window.confirm(`Delete the watchlist “${w.name}”? Its past notifications stay.`)) return
    try {
      await api.watchlists.remove(w.id)
      setNotice(`Deleted “${w.name}”.`)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const togglePause = async (w: Watchlist) => {
    try {
      const { name, keywords, priorities, event_types, source_id } = w
      await api.watchlists.update(w.id, { name, keywords, priorities, event_types, source_id, is_active: !w.is_active })
      setNotice(`${w.is_active ? 'Paused' : 'Resumed'} “${w.name}”.`)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div>
      <PageHeader
        title="Watchlists"
        description="Follow the events that matter to you. When an ingestion job brings in an event that matches, you get a notification (the bell in the header). Watchlists are private to you."
        actions={<Button onClick={() => setEditing('new')}>New watchlist</Button>}
      />
      {error && <ErrorState message={error} />}
      <div aria-live="polite">
        {notice && <div className="mb-3 rounded-md border border-status-good/40 bg-status-good/10 px-3 py-2 text-sm text-status-good">{notice}</div>}
      </div>
      {!lists && !error && <Spinner />}
      {lists && lists.length === 0 && <EmptyState message="No watchlists yet. Create one to be told about matching events as they arrive." />}
      {lists && lists.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2">
          {lists.map((w) => (
            <li key={w.id} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="truncate text-sm font-semibold text-slate-100">
                    <Link to={`/watchlists/${w.id}`} className="text-slate-100 hover:underline">{w.name}</Link>
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-400">Events that {describeConditions(w, sources[w.source_id ?? '']).join(', ')}</p>
                </div>
                <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${w.is_active ? 'border-status-good/40 text-green-300' : 'border-charcoal-600 text-slate-400'}`}>
                  {w.is_active ? 'Active' : 'Paused'}
                </span>
              </div>
              <p className="mt-3 text-xs text-slate-300">
                {w.match_count === 0 ? 'No matches yet' : `${w.match_count} ${w.match_count === 1 ? 'match' : 'matches'}`}
                {w.last_matched_at && <> · last {relativeTime(w.last_matched_at)}</>}
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Button variant="secondary" onClick={() => setEditing(w)}>Edit</Button>
                <Button variant="secondary" onClick={() => togglePause(w)}>{w.is_active ? 'Pause' : 'Resume'}</Button>
                <Button variant="danger" onClick={() => remove(w)}>Delete</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <WatchlistForm
          initial={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={(w) => {
            setNotice(editing === 'new' ? `Created “${w.name}”.` : `Saved “${w.name}”.`)
            setEditing(null)
            load()
          }}
        />
      )}
    </div>
  )
}
