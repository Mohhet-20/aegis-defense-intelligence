import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Watchlist, WatchlistPreview } from '../types/api'
import { Button, Card, DataOriginBadge, EmptyState, ErrorState, PageHeader, Spinner } from '../components/ui/Primitives'
import { WatchlistForm } from '../components/watchlists/WatchlistForm'
import { describeConditions } from '../components/watchlists/watchlistFormat'

/** One watchlist: its conditions and what it matched in the last 30 days. */
export function WatchlistDetailPage() {
  const { watchlistId = '' } = useParams()
  const [wl, setWl] = useState<Watchlist | null>(null)
  const [preview, setPreview] = useState<WatchlistPreview | null>(null)
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    api.watchlists.get(watchlistId).then(setWl, (e) => setError((e as Error).message))
    api.watchlists.preview(watchlistId).then(setPreview, () => undefined)
  }, [watchlistId])
  useEffect(load, [load])

  if (error) return <ErrorState message={error} />
  if (!wl) return <Spinner />

  return (
    <div>
      <PageHeader
        title={wl.name}
        description={<>Events that {describeConditions(wl).join(', ')}. {wl.is_active ? 'New matches raise a notification.' : 'Paused: no notifications.'}</>}
        actions={<Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}
      />
      <p className="mb-4 text-sm">
        <Link to="/watchlists" className="text-accent-400">All watchlists</Link>
      </p>
      <Card>
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">
          {preview ? `Matches in the last ${preview.days} days: ${preview.total}` : 'Matches'}
        </h2>
        {!preview && <Spinner />}
        {preview && preview.events.length === 0 && <EmptyState message="Nothing matched in the last 30 days." />}
        {preview && preview.events.length > 0 && (
          <ul className="divide-y divide-charcoal-700">
            {preview.events.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div className="min-w-0">
                  <Link to={`/events/${e.id}`} className="text-sm text-accent-400">{e.title}</Link>
                  <div className="text-xs text-slate-400">
                    {e.event_type}
                    {e.priority && <> · priority {e.priority}</>} · <time dateTime={e.observed_at}>{new Date(e.observed_at).toLocaleString()}</time>
                  </div>
                </div>
                <DataOriginBadge origin={e.data_origin} />
              </li>
            ))}
          </ul>
        )}
        {preview && preview.total > preview.events.length && (
          <p className="mt-3 text-xs text-slate-400">Showing the newest {preview.events.length} of {preview.total}.</p>
        )}
      </Card>
      {editing && (
        <WatchlistForm
          initial={wl}
          onClose={() => setEditing(false)}
          onSaved={() => {
            setEditing(false)
            load()
          }}
        />
      )}
    </div>
  )
}
