import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { WorkspaceInvestigation } from '../../types/workspace'
import { Button, Card, Field, StatusPill, inputClass } from '../ui/Primitives'
import { LoadState } from './InvestigationBits'
import { errorText, useLoad } from './useLoad'

const KINDS = [
  { key: 'related', label: 'Related to' },
  { key: 'duplicate', label: 'Duplicate of' },
  { key: 'follow_up', label: 'Follow-up of' },
]

/** Links to other investigations, and starting a follow-up case. The server only shows links to cases
 *  the viewer can open; the rest are counted. */
export function RelatedCard({ inv, editable, canWrite }: { inv: WorkspaceInvestigation; editable: boolean; canWrite: boolean }) {
  const navigate = useNavigate()
  const relations = useLoad(() => api.workspace.relations(inv.id), [inv.id])
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [results, setResults] = useState<WorkspaceInvestigation[] | null>(null)
  const [target, setTarget] = useState('')
  const [kind, setKind] = useState('related')
  const [note, setNote] = useState('')
  const [copyTasks, setCopyTasks] = useState(true)
  const [busy, setBusy] = useState(false)

  const linked = new Set((relations.data?.items ?? []).map((r) => r.other.id))

  async function find(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const page = await api.workspace.list({ q: search.trim() || undefined, pageSize: 10, sortBy: 'updated_at', sortDir: 'desc' })
      const found = page.items.filter((i) => i.id !== inv.id && !linked.has(i.id))
      setResults(found)
      setTarget(found[0]?.id ?? '')
    } catch (err) {
      setError(errorText(err, 'Search failed.'))
    }
  }

  async function link(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await api.workspace.addRelation(inv.id, { to_investigation_id: target, kind, note: note.trim() || undefined })
      setResults(null)
      setTarget('')
      setNote('')
      relations.reload()
    } catch (err) {
      setError(errorText(err, 'Could not link the case.'))
    }
  }

  async function unlink(id: string) {
    setError(null)
    try {
      await api.workspace.removeRelation(inv.id, id)
      relations.reload()
    } catch (err) {
      setError(errorText(err, 'Could not remove the link.'))
    }
  }

  async function followUp() {
    setBusy(true)
    setError(null)
    try {
      const created = await api.workspace.followUp(inv.id, { copy_open_tasks: copyTasks })
      navigate(`/investigations/${created.id}`)
    } catch (err) {
      setError(errorText(err, 'Could not open a follow-up case.'))
      setBusy(false)
    }
  }

  return (
    <Card>
      <h2 className="mb-3 text-sm font-semibold text-slate-200">Related investigations</h2>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <LoadState loading={relations.loading && !relations.data} error={relations.error}>
        {relations.data && relations.data.items.length === 0 && relations.data.hidden_count === 0 && (
          <p className="text-sm text-slate-400">No linked investigations.</p>
        )}
        {relations.data && relations.data.items.length > 0 && (
          <ul aria-label="Related investigations" className="divide-y divide-charcoal-700 text-sm">
            {relations.data.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                <div className="min-w-0">
                  <span className="text-xs text-slate-400">{r.label} </span>
                  <Link to={`/investigations/${r.other.id}`} className="text-accent-400 hover:underline">{r.other.title}</Link>{' '}
                  <StatusPill status={r.other.status} />
                  {r.note && <div className="text-xs text-slate-400">{r.note}</div>}
                </div>
                {editable && (
                  <button type="button" aria-label={`Unlink ${r.other.title}`} className="text-xs text-status-critical hover:underline" onClick={() => unlink(r.id)}>
                    Unlink
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {relations.data && relations.data.hidden_count > 0 && (
          <p className="mt-1 text-xs text-slate-400">
            {relations.data.hidden_count} more linked {relations.data.hidden_count === 1 ? 'case is' : 'cases are'} restricted and not visible to you.
          </p>
        )}
      </LoadState>

      {editable && (
        <div className="mt-3 space-y-2 border-t border-charcoal-700 pt-3">
          <form onSubmit={find} className="flex flex-wrap items-end gap-2">
            <Field label="Find a case to link"><input className={inputClass} value={search} onChange={(e) => setSearch(e.target.value)} maxLength={200} placeholder="Title or description" /></Field>
            <Button type="submit" variant="secondary">Find cases</Button>
          </form>
          {results && results.length === 0 && <p className="text-xs text-slate-400">No other cases match.</p>}
          {results && results.length > 0 && (
            <form onSubmit={link} aria-label="Link a case" className="flex flex-wrap items-end gap-2">
              <Field label="This case is"><select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}</select></Field>
              <Field label="Case"><select className={inputClass} value={target} onChange={(e) => setTarget(e.target.value)}>{results.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select></Field>
              <Field label="Note (optional)"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} /></Field>
              <Button type="submit" disabled={!target}>Link case</Button>
            </form>
          )}
        </div>
      )}

      {canWrite && (
        <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-charcoal-700 pt-3">
          <Button variant="secondary" onClick={followUp} disabled={busy}>{busy ? 'Opening…' : 'Open a follow-up case'}</Button>
          <label className="flex items-center gap-1.5 text-xs text-slate-400">
            <input type="checkbox" checked={copyTasks} onChange={(e) => setCopyTasks(e.target.checked)} /> copy open tasks
          </label>
          <p className="w-full text-xs text-slate-400">A new case with this one’s description, priority, tags, purpose and team, linked back here. Evidence and notes stay on this case.</p>
        </div>
      )}
    </Card>
  )
}
