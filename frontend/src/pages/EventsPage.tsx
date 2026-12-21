import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../api/client'
import { useAuth } from '../context/auth'
import type { AegisEvent, DataSource, Page, Watchlist, WatchlistInput } from '../types/api'
import { DataTable, Pagination } from '../components/tables/DataTable'
import { Button, DataOriginBadge, EmptyState, ErrorState, Field, PageHeader, Spinner, StatusPill, inputClass } from '../components/ui/Primitives'
import { WatchlistForm } from '../components/watchlists/WatchlistForm'
import { PRIORITIES } from '../components/watchlists/watchlistFormat'

const FILTERS = ['q', 'priority', 'source_id', 'event_type', 'data_origin'] as const
type FilterKey = (typeof FILTERS)[number]
const SEARCH_DEBOUNCE_MS = 300

/** Event list with filters kept in the URL, so a search can be bookmarked, shared or followed
 *  from the analytics drill-down links, and turned into a watchlist in one step. */
export function EventsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const filters = Object.fromEntries(FILTERS.map((k) => [k, params.get(k) ?? ''])) as Record<FilterKey, string>
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [text, setText] = useState(filters.q)
  const [sources, setSources] = useState<DataSource[]>([])
  const [data, setData] = useState<Page<AegisEvent> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [watching, setWatching] = useState(false)
  const [saved, setSaved] = useState<Watchlist | null>(null)

  const canExport = user?.role === 'administrator' || user?.role === 'analyst'
  const key = FILTERS.map((k) => filters[k]).join('\u0000')

  const update = (changes: Partial<Record<FilterKey | 'page', string>>) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(changes)) {
          if (v) next.set(k, v)
          else next.delete(k)
        }
        if (!('page' in changes)) next.delete('page') // a new filter starts again at page 1
        return next
      },
      { replace: true },
    )

  useEffect(() => {
    api.sources.list(1, 100).then((p) => setSources(p.items), () => setSources([]))
  }, [])

  // The search box updates the URL after a pause; the URL changing elsewhere (back button, a link)
  // updates the box.
  useEffect(() => {
    if (text.trim() === filters.q) return
    const t = window.setTimeout(() => update({ q: text.trim() }), SEARCH_DEBOUNCE_MS)
    return () => window.clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- update is recreated every render
  }, [text, filters.q])
  useEffect(() => {
    setText((t) => (t.trim() === filters.q ? t : filters.q))
  }, [filters.q])

  useEffect(() => {
    let current = true
    setLoading(true)
    api.events
      .list({
        page,
        page_size: 20,
        q: filters.q || undefined,
        priority: filters.priority || undefined,
        source_id: filters.source_id || undefined,
        event_type: filters.event_type || undefined,
        data_origin: filters.data_origin || undefined,
      })
      .then((d) => {
        if (!current) return
        setData(d)
        setError(null)
      })
      .catch((e) => current && setError(e.message))
      .finally(() => current && setLoading(false))
    return () => {
      current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` stands for every filter
  }, [page, key])

  async function handleExport() {
    setExporting(true)
    setExportError(null)
    try {
      await api.events.exportDownload({
        q: filters.q || undefined,
        priority: filters.priority || undefined,
        source_id: filters.source_id || undefined,
        event_type: filters.event_type || undefined,
        data_origin: filters.data_origin || undefined,
        format: 'csv',
      })
    } catch (err) {
      setExportError(err instanceof ApiError ? err.message : 'Export failed.')
    } finally {
      setExporting(false)
    }
  }

  const filtered = FILTERS.some((k) => filters[k])
  const watchable = Boolean(filters.q || filters.priority || filters.source_id || filters.event_type)
  const sourceName = sources.find((s) => s.id === filters.source_id)?.name
  const preset: Partial<WatchlistInput> = {
    name: [filters.q, filters.priority, filters.event_type, sourceName].filter(Boolean).join(' · ').slice(0, 100),
    keywords: filters.q,
    priorities: filters.priority ? [filters.priority] : [],
    event_types: filters.event_type ? [filters.event_type] : [],
    source_id: filters.source_id || null,
  }

  return (
    <div>
      <PageHeader
        title="Event Explorer"
        description="Events ingested from registered data sources."
        actions={
          <div className="flex shrink-0 flex-wrap gap-2 sm:justify-end">
            {watchable && (
              <Button variant="secondary" onClick={() => setWatching(true)}>
                Watch this search
              </Button>
            )}
            {canExport && (
              <Button variant="secondary" onClick={handleExport} disabled={exporting}>
                {exporting ? 'Exporting…' : 'Export CSV'}
              </Button>
            )}
          </div>
        }
      />
      {exportError && <div className="mb-4"><ErrorState message={exportError} /></div>}
      {saved && (
        <p role="status" className="mb-4 rounded-md border border-status-good/30 bg-status-good/10 px-3 py-2 text-sm text-status-good">
          Watching “{saved.name}”: new events that match will appear under the bell.{' '}
          {filters.data_origin && 'The data-origin filter is not part of a watchlist. '}
          <Link to={`/watchlists/${saved.id}`} className="underline">Open the watchlist</Link>
        </p>
      )}

      <form role="search" aria-label="Filter events" className="mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5" onSubmit={(e) => e.preventDefault()}>
        <Field label="Keywords">
          <input
            type="search"
            className={inputClass}
            placeholder="Every word must appear"
            value={text}
            maxLength={200}
            onChange={(e) => setText(e.target.value)}
          />
        </Field>
        <Field label="Priority">
          <select className={inputClass} value={filters.priority} onChange={(e) => update({ priority: e.target.value })}>
            <option value="">Any</option>
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
        </Field>
        <Field label="Source">
          <select className={inputClass} value={filters.source_id} onChange={(e) => update({ source_id: e.target.value })}>
            <option value="">Any</option>
            {filters.source_id && !sourceName && <option value={filters.source_id}>Selected source</option>}
            {sources.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Event type">
          <input
            className={inputClass}
            placeholder="e.g. perimeter_motion"
            value={filters.event_type}
            onChange={(e) => update({ event_type: e.target.value })}
          />
        </Field>
        <Field label="Data origin">
          <select className={inputClass} value={filters.data_origin} onChange={(e) => update({ data_origin: e.target.value })}>
            <option value="">All</option>
            <option value="user_upload">user_upload</option>
            <option value="external_source">external_source</option>
            <option value="synthetic_demo">synthetic_demo</option>
          </select>
        </Field>
      </form>

      <div className="mb-3 flex min-h-6 items-center gap-3 text-xs text-slate-400">
        <p role="status">
          {data && !loading ? `${data.total.toLocaleString()} ${data.total === 1 ? 'event' : 'events'}${filtered ? (data.total === 1 ? ' matches' : ' match') + ' these filters' : ''}` : ''}
        </p>
        {filtered && (
          <button
            type="button"
            className="inline-flex min-h-6 items-center text-accent-400 hover:underline"
            onClick={() => {
              setText('')
              setParams(new URLSearchParams(), { replace: true })
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      {error && <ErrorState message={error} />}
      {loading && !data && <Spinner />}
      {data && data.items.length === 0 && <EmptyState message="No events match these filters." />}
      {data && data.items.length > 0 && (
        <>
          <DataTable
            rows={data.items}
            onRowClick={(row) => navigate(`/events/${row.id}`)}
            columns={[
              { header: 'Title', render: (r) => r.title },
              { header: 'Type', render: (r) => r.event_type },
              { header: 'Priority', render: (r) => (r.priority ? <StatusPill status={r.priority} /> : <span className="text-slate-500">--</span>) },
              { header: 'Observed', render: (r) => new Date(r.observed_at).toLocaleString() },
              { header: 'Origin', render: (r) => <DataOriginBadge origin={r.data_origin} /> },
            ]}
          />
          <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPageChange={(p) => update({ page: p > 1 ? String(p) : '' })} />
        </>
      )}

      {watching && (
        <WatchlistForm
          preset={preset}
          onClose={() => setWatching(false)}
          onSaved={(w) => {
            setWatching(false)
            setSaved(w)
          }}
        />
      )}
    </div>
  )
}
