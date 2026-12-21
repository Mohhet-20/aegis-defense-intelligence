import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, useLoad } from '../components/investigations/useLoad'
import { KINDS, RELIABILITY, flagText, kindLabel, statusMeta } from '../components/sources/sourceDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'

/** The source registry: every source with the reliability it is credited with and how its reporting held up. */
export function IntelSourcesPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const editable = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const list = useLoad(() => api.intelSources.list(), [])
  const [f, setF] = useState({ codename: '', kind: 'human', reliability: '', description: '' })
  const [error, setError] = useState<string | null>(null)
  const items = list.data ?? []
  const flagged = items.filter((s) => s.record.flag).length

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const s = await api.intelSources.create({ codename: f.codename.trim(), kind: f.kind, description: f.description.trim(), stated_reliability: f.reliability || null })
      navigate(`/intel-sources/${s.id}`)
    } catch (err) { setError(errorText(err, 'The source was not saved.')) }
  }

  return (
    <div>
      <PageHeader title="Source registry" description="Where reporting comes from, the reliability each source is credited with, and how its reporting has been graded and corroborated since." />
      {flagged > 0 && <p className="mb-3 text-sm text-status-warning">{flagged} source{flagged === 1 ? '' : 's'} with a track record that disagrees with the credited reliability.</p>}
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0 ? <Card><p className="text-sm text-slate-300">No sources registered. Register a source, then attribute evidence to it from the case's Evidence tab.</p></Card> : (
          <ul aria-label="Sources" className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {items.map((s) => {
              const st = statusMeta(s.status)
              const flag = flagText(s.record, s.stated_reliability)
              return (
                <li key={s.id} className={`rounded-lg border bg-charcoal-800/60 p-4 ${flag ? 'border-status-warning/60' : 'border-charcoal-600/60'}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <Link to={`/intel-sources/${s.id}`} className="font-mono text-base font-semibold text-accent-400 hover:underline">{s.codename}</Link>
                    <span className="text-xs text-slate-400">{kindLabel(s.kind)}</span>
                    <span className={`rounded border px-1.5 py-0.5 text-[11px] ${st.tone}`}>{st.label}</span>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                    <div><div className="font-mono text-xl font-semibold text-slate-100">{s.stated_reliability ?? '–'}</div><div className="text-[11px] text-slate-400">Credited</div></div>
                    <div><div className="font-mono text-xl font-semibold text-slate-100">{s.record.corroboration_rate === null ? '–' : `${s.record.corroboration_rate}%`}</div><div className="text-[11px] text-slate-400">Corroborated</div></div>
                    <div><div className="font-mono text-xl font-semibold text-slate-100">{s.evidence_count}</div><div className="text-[11px] text-slate-400">Reports</div></div>
                  </div>
                  {flag && <p className="mt-2 text-xs text-status-warning">{flag}</p>}
                  {s.handler_name && <p className="mt-2 text-xs text-slate-400">Handler: {s.handler_name}</p>}
                </li>
              )
            })}
          </ul>
        )}
      </LoadState>
      {editable && (
        <Card className="mt-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Register a source</h2>
          <form onSubmit={create} aria-label="Register a source" className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 lg:items-end">
            <Field label="Code name"><input className={inputClass} value={f.codename} onChange={(e) => setF({ ...f, codename: e.target.value })} maxLength={60} required placeholder="e.g. NIGHTJAR" /></Field>
            <Field label="Kind"><select className={inputClass} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{KINDS.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}</select></Field>
            <Field label="Credited reliability"><select className={inputClass} value={f.reliability} onChange={(e) => setF({ ...f, reliability: e.target.value })}>
              <option value="">Not yet credited</option>{RELIABILITY.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
            </select></Field>
            <Button type="submit" disabled={!f.codename.trim()}>Register</Button>
            <div className="sm:col-span-2 lg:col-span-4"><Field label="Description (no true identities)"><input className={inputClass} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} maxLength={2000} /></Field></div>
          </form>
          {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
        </Card>
      )}
    </div>
  )
}
