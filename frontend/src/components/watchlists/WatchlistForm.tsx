import { useEffect, useId, useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { DataSource, Watchlist, WatchlistInput } from '../../types/api'
import { PRIORITIES } from './watchlistFormat'
import { Button, ErrorState, Field, Modal, inputClass } from '../ui/Primitives'

/** Create or edit a watchlist. Calls `onSaved` with the stored watchlist. `preset` fills a new one
 *  (for example from the Event Explorer's current search). */
export function WatchlistForm({
  initial,
  preset,
  onSaved,
  onClose,
}: {
  initial?: Watchlist
  preset?: Partial<WatchlistInput>
  onSaved: (w: Watchlist) => void
  onClose: () => void
}) {
  const ids = useId()
  const start = initial ?? preset
  const [name, setName] = useState(start?.name ?? '')
  const [keywords, setKeywords] = useState(start?.keywords ?? '')
  const [priorities, setPriorities] = useState<Set<string>>(new Set(start?.priorities ?? []))
  const [types, setTypes] = useState((start?.event_types ?? []).join(', '))
  const [sourceId, setSourceId] = useState(start?.source_id ?? '')
  const [active, setActive] = useState(initial?.is_active ?? true)
  const [sources, setSources] = useState<DataSource[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.sources.list(1, 100).then((p) => setSources(p.items), () => setSources([]))
  }, [])

  const toggle = (p: string) =>
    setPriorities((s) => {
      const next = new Set(s)
      if (next.has(p)) next.delete(p)
      else next.add(p)
      return next
    })

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    const body: WatchlistInput = {
      name: name.trim(),
      keywords: keywords.trim(),
      priorities: PRIORITIES.filter((p) => priorities.has(p)),
      event_types: types.split(',').map((t) => t.trim()).filter(Boolean),
      source_id: sourceId || null,
      is_active: active,
    }
    try {
      onSaved(initial ? await api.watchlists.update(initial.id, body) : await api.watchlists.create(body))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={initial ? `Edit watchlist — ${initial.name}` : 'New watchlist'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Name">
          <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
        </Field>
        <Field label="Keywords (every word must appear in the title or description)">
          <input className={inputClass} value={keywords} onChange={(e) => setKeywords(e.target.value)} maxLength={200} placeholder="e.g. north gate" />
        </Field>
        <fieldset>
          <legend className="mb-1 text-xs font-medium text-slate-300">Priority (any of)</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-2">
            {PRIORITIES.map((p) => (
              <label key={p} className="inline-flex min-h-6 cursor-pointer items-center gap-2 text-sm capitalize text-slate-200">
                <input type="checkbox" className="h-4 w-4 accent-accent-500" checked={priorities.has(p)} onChange={() => toggle(p)} />
                {p}
              </label>
            ))}
          </div>
        </fieldset>
        <Field label="Event types (comma-separated, any of)">
          <input className={inputClass} value={types} onChange={(e) => setTypes(e.target.value)} placeholder="e.g. perimeter_motion, vehicle_track" />
        </Field>
        <Field label="Source">
          <select className={inputClass} value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
            <option value="">Any source</option>
            {sources.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </Field>
        <label htmlFor={`${ids}-active`} className="inline-flex min-h-6 cursor-pointer items-center gap-2 text-sm text-slate-200">
          <input id={`${ids}-active`} type="checkbox" className="h-4 w-4 accent-accent-500" checked={active} onChange={(e) => setActive(e.target.checked)} />
          Notify me about new matches
        </label>
        <p className="text-xs text-slate-400">
          Matching runs after each ingestion job. Watchlists are private to you. Fill in at least one condition.
        </p>
        {error && <ErrorState message={error} />}
        <div className="flex gap-2">
          <Button type="submit" disabled={busy || !name.trim()}>{busy ? 'Saving…' : initial ? 'Save changes' : 'Create watchlist'}</Button>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Modal>
  )
}
