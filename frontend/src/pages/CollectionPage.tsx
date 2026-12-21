import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, useLoad } from '../components/investigations/useLoad'
import { SOURCES, TASK_STATUSES, sourceLabel, taskStatusLabel } from '../components/tradecraft/tradecraftDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'
import type { CollectionMatrix, CollectionStatus, CollectionTask } from '../types/workspace'

function Cell({ active, reported, label }: { active: number; reported: number; label: string }) {
  const total = active + reported
  if (total === 0) return <td className="px-1 py-1"><span className="sr-only">{label}: none</span><span aria-hidden="true" className="block h-7 rounded bg-charcoal-900/60" /></td>
  const shade = active >= 3 ? 'bg-accent-500/60' : active === 2 ? 'bg-accent-500/40' : active === 1 ? 'bg-accent-500/25' : 'bg-status-good/20'
  return (
    <td className="px-1 py-1">
      <span className={`flex h-7 items-center justify-center gap-1 rounded text-xs text-slate-100 ${shade}`} title={`${label}: ${active} active, ${reported} reported`}>
        <span className="sr-only">{label}: </span>{active > 0 && <span>{active}<span className="sr-only"> active</span></span>}
        {reported > 0 && <span className="text-status-good">{active > 0 && <span aria-hidden="true">·</span>}{reported}<span aria-hidden="true">✓</span><span className="sr-only"> reported</span></span>}
      </span>
    </td>
  )
}

function TaskRow({ t, editable, onSaved }: { t: CollectionTask; editable: boolean; onSaved: (msg: string) => void }) {
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState<CollectionStatus>(t.status)
  const [result, setResult] = useState(t.result)
  const [error, setError] = useState<string | null>(null)
  async function save(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { await api.tradecraft.updateCollection(t.id, { status, result: result.trim() }); setOpen(false); onSaved(`${t.title}: ${taskStatusLabel(status)}.`) }
    catch (err) { setError(errorText(err, 'The task was not saved.')) }
  }
  return (
    <li className={`rounded-md border p-3 ${t.overdue ? 'border-status-warning/60' : 'border-charcoal-700'} bg-charcoal-900/40`}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded bg-charcoal-700 px-1.5 py-0.5 font-mono text-xs text-slate-100">{t.requirement_code}</span>
        <span className="text-slate-100">{t.title}</span>
        <span className="rounded border border-charcoal-600 px-1.5 py-0.5 text-[11px] text-slate-300">{sourceLabel(t.source_type)}</span>
        <span className="text-xs text-slate-300">{taskStatusLabel(t.status)}</span>
        {t.due_date && <span className={`text-xs ${t.overdue ? 'font-semibold text-status-warning' : 'text-slate-400'}`}>{t.overdue ? 'Overdue since' : 'Due'} {t.due_date}</span>}
        {t.assignee_name && <span className="text-xs text-slate-400">· {t.assignee_name}</span>}
        {t.investigation_id && <Link to={`/investigations/${t.investigation_id}`} className="text-xs text-accent-400 hover:underline">{t.investigation_title}</Link>}
      </div>
      {t.result && <p className="mt-1 border-l-2 border-status-good/60 pl-2 text-xs text-slate-300">{t.result}</p>}
      {error && <p role="alert" className="mt-1 text-xs text-status-critical">{error}</p>}
      {editable && !open && <button type="button" aria-label={`Update ${t.title}`} className="mt-1 min-h-6 text-xs text-accent-400 hover:underline" onClick={() => setOpen(true)}>Update</button>}
      {open && (
        <form onSubmit={save} aria-label={`Update ${t.title}`} className="mt-2 grid gap-2 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
          <Field label="Status"><select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value as CollectionStatus)}>{TASK_STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></Field>
          <Field label="What came back"><input className={inputClass} value={result} onChange={(e) => setResult(e.target.value)} maxLength={2000} /></Field>
          <div className="flex gap-2"><Button type="submit">Save</Button><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button></div>
        </form>
      )}
    </li>
  )
}

function Matrix({ m }: { m: CollectionMatrix }) {
  return (
    <div className="relative overflow-x-auto" role="region" aria-label="Collection matrix" tabIndex={0}>
      <table className="w-full border-separate border-spacing-0 text-sm">
        <caption className="sr-only">Open requirements by source type: active tasks, and reported ones with a tick</caption>
        <thead>
          <tr className="text-xs text-slate-400">
            <th scope="col" className="min-w-[14rem] pb-2 pr-2 text-left font-medium">Requirement</th>
            {SOURCES.map((s) => <th key={s.key} scope="col" className={`min-w-[4.5rem] px-1 pb-2 text-center font-medium ${m.used_sources.includes(s.key) ? 'text-slate-200' : ''}`}>{s.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {m.rows.map((r) => (
            <tr key={r.id} className="align-middle">
              <th scope="row" className="border-t border-charcoal-700 py-1.5 pr-2 text-left font-normal">
                <span className="mr-1 font-mono text-xs font-semibold text-slate-100">{r.code}</span>
                <span className="text-xs text-slate-300">{r.question.length > 70 ? `${r.question.slice(0, 67)}…` : r.question}</span>
                {r.uncovered && <span className="ml-1 rounded bg-status-critical/15 px-1.5 py-0.5 text-[11px] font-semibold text-status-critical">Nothing being collected</span>}
                {r.overdue > 0 && <span className="ml-1 text-[11px] font-semibold text-status-warning">{r.overdue} overdue</span>}
              </th>
              {SOURCES.map((s) => <Cell key={s.key} label={s.label} active={r.cells[s.key]?.active ?? 0} reported={r.cells[s.key]?.reported ?? 0} />)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The collection plan: for every open requirement, what is being collected from which kind of source, the
 *  gaps nobody is covering, and the caller's own collection tasks. */
export function CollectionPage() {
  const { user } = useAuth()
  const editable = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const data = useLoad(() => api.tradecraft.collection(), [])
  const staff = useLoad(() => (editable ? api.continuity.workload() : Promise.resolve(null)), [editable])
  const [selected, setSelected] = useState('')
  const tasks = useLoad(() => (selected ? api.tradecraft.requirementCollection(selected) : Promise.resolve([])), [selected])
  const [f, setF] = useState({ title: '', source: 'human', assignee: '', due: '' })
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const m = data.data
  const reload = (msg: string) => { setStatus(msg); data.reload(); tasks.reload() }

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await api.tradecraft.addCollection({ requirement_id: selected, title: f.title.trim(), source_type: f.source, assigned_user_id: f.assignee || null, due_date: f.due || null })
      setF((x) => ({ ...x, title: '' }))
      reload(`${f.title.trim()} added to the plan.`)
    } catch (err) { setError(errorText(err, 'The task was not saved.')) }
  }

  return (
    <div>
      <PageHeader title="Collection plan" description={<>What is being collected to answer each open <Link to="/requirements" className="text-accent-400 hover:underline">requirement</Link>, from which kind of source, and where nothing is.</>} />
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={data.loading && !m} error={data.error}>
        {m && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-4" aria-label="Collection summary">
              {([['Open requirements', m.rows.length, false], ['With nothing being collected', m.uncovered, m.uncovered > 0], ['Overdue tasks', m.overdue, m.overdue > 0], ['My open tasks', m.mine.length, false]] as [string, number, boolean][]).map(([label, n, bad]) => (
                <div key={label} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3">
                  <div className="text-xs text-slate-400">{label}</div>
                  <div className={`text-2xl font-semibold ${bad ? 'text-status-critical' : 'text-slate-100'}`}>{n}</div>
                </div>
              ))}
            </div>
            <Card>{m.rows.length === 0 ? <p className="text-sm text-slate-300">No open requirements. <Link to="/requirements" className="text-accent-400 hover:underline">Write one</Link> to plan collection against it.</p> : <Matrix m={m} />}</Card>
            {m.mine.length > 0 && (
              <Card>
                <h2 className="mb-2 text-sm font-semibold text-slate-200">My collection tasks</h2>
                <ul aria-label="My collection tasks" className="space-y-2">{m.mine.map((t) => <TaskRow key={`${t.id}:${t.updated_at}`} t={t} editable={editable} onSaved={reload} />)}</ul>
              </Card>
            )}
            {m.rows.length > 0 && (
              <Card>
                <h2 className="mb-2 text-sm font-semibold text-slate-200">Tasks for a requirement</h2>
                <Field label="Requirement">
                  <select className={inputClass} value={selected} onChange={(e) => setSelected(e.target.value)}>
                    <option value="">Choose…</option>
                    {m.rows.map((r) => <option key={r.id} value={r.id}>{r.code}: {r.question.slice(0, 80)}</option>)}
                  </select>
                </Field>
                {selected && (
                  <div className="mt-3 space-y-3">
                    <LoadState loading={tasks.loading && !tasks.data} error={tasks.error}>
                      {(tasks.data ?? []).length === 0 ? <p className="text-sm text-slate-400">Nothing planned yet.</p> : (
                        <ul aria-label="Tasks for this requirement" className="space-y-2">{(tasks.data ?? []).map((t) => <TaskRow key={`${t.id}:${t.updated_at}`} t={t} editable={editable} onSaved={reload} />)}</ul>
                      )}
                    </LoadState>
                    {editable && (
                      <form onSubmit={add} aria-label="Add a collection task" className="grid gap-2 border-t border-charcoal-700 pt-3 sm:grid-cols-2">
                        <div className="sm:col-span-2"><Field label="What to collect"><input className={inputClass} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} maxLength={300} required placeholder="e.g. Interview the night guard" /></Field></div>
                        <Field label="Source type"><select className={inputClass} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>{SOURCES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></Field>
                        <Field label="Assigned to"><select className={inputClass} value={f.assignee} onChange={(e) => setF({ ...f, assignee: e.target.value })}>
                          <option value="">Nobody yet</option>
                          {(staff.data?.people ?? []).map((p) => <option key={p.user_id} value={p.user_id}>{p.name}</option>)}
                        </select></Field>
                        <Field label="Due"><input type="date" className={inputClass} value={f.due} onChange={(e) => setF({ ...f, due: e.target.value })} /></Field>
                        <div className="flex items-end"><Button type="submit" disabled={!f.title.trim()}>Add to plan</Button></div>
                        {error && <p role="alert" className="text-sm text-status-critical sm:col-span-2">{error}</p>}
                      </form>
                    )}
                  </div>
                )}
              </Card>
            )}
          </div>
        )}
      </LoadState>
    </div>
  )
}
