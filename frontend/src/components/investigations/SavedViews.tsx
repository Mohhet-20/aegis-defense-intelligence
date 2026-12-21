import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { SavedView } from '../../types/workspace'
import { Button, inputClass } from '../ui/Primitives'
import { filterQuery } from './savedViewQuery'
import { errorText } from './useLoad'

/** Your own named filter sets for a list page, kept on the server so they follow you between browsers. */
export function SavedViews({ page, path, search, keys }: { page: string; path: string; search: string; keys: readonly string[] }) {
  const [views, setViews] = useState<SavedView[]>([])
  const [naming, setNaming] = useState(false)
  const [name, setName] = useState('')
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const current = filterQuery(search, keys)

  const load = useCallback(() => {
    api.workspace.savedViews(page).then((v) => setViews(Array.isArray(v) ? v : []), () => setViews([]))
  }, [page])
  useEffect(load, [load])

  async function save(e: FormEvent) {
    e.preventDefault()
    setMessage(null)
    try {
      const saved = await api.workspace.saveView({ page, name, query: current })
      setMessage({ ok: true, text: `Saved view “${saved.name}”.` })
      setNaming(false)
      setName('')
      load()
    } catch (err) {
      setMessage({ ok: false, text: errorText(err, 'Could not save the view.') })
    }
  }

  async function remove(v: SavedView) {
    setMessage(null)
    try {
      await api.workspace.deleteView(v.id)
      setMessage({ ok: true, text: `Deleted view “${v.name}”.` })
      load()
    } catch (err) {
      setMessage({ ok: false, text: errorText(err, 'Could not delete the view.') })
    }
  }

  return (
    <div className="mb-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Saved views</span>
        {views.length === 0 && !naming && <span className="text-xs text-slate-400">None yet: set the filters below, then save them.</span>}
        <ul aria-label="Saved views" className="flex flex-wrap gap-1.5">
          {views.map((v) => {
            const active = v.query === current
            return (
              <li key={v.id} className={`flex items-center rounded-full border text-xs ${active ? 'border-accent-500 bg-accent-500/15' : 'border-charcoal-600 bg-charcoal-800'}`}>
                <Link to={v.query ? `${path}?${v.query}` : path} aria-current={active ? 'true' : undefined} className="py-1 pl-3 pr-1.5 text-slate-200 hover:underline">
                  {v.name}
                </Link>
                <button type="button" aria-label={`Delete view ${v.name}`} title="Delete view" onClick={() => remove(v)}
                  className="rounded-full px-2 py-1 text-slate-400 hover:text-status-critical">
                  ×
                </button>
              </li>
            )
          })}
        </ul>
        {!naming && <Button variant="secondary" onClick={() => { setMessage(null); setNaming(true) }}>Save current view</Button>}
        {naming && (
          <form onSubmit={save} aria-label="Save current view" className="flex flex-wrap items-center gap-2">
            <label htmlFor="saved-view-name" className="text-xs text-slate-400">View name</label>
            <input id="saved-view-name" className={`${inputClass} w-48`} value={name} maxLength={80} required autoFocus onChange={(e) => setName(e.target.value)} />
            <Button type="submit" disabled={!name.trim()}>Save</Button>
            <Button variant="secondary" onClick={() => setNaming(false)}>Cancel</Button>
          </form>
        )}
      </div>
      <p role="status" className={`mt-1 text-sm empty:mt-0 ${message?.ok ? 'text-status-good' : 'text-status-critical'}`}>{message?.text ?? ''}</p>
    </div>
  )
}
