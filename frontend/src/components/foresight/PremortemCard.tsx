import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { CauseCategory, CauseStatus, Premortem, PremortemCause } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { CATEGORIES, CAUSE_STATUS, SCALE, categoryLabel, riskBand } from './foresightDisplay'

type Cell = { l: number; i: number } | null

/** Likelihood (rows, high at the top) by impact (columns): open causes per cell. A cell filters the list. */
function HeatGrid({ grid, cell, onCell }: { grid: number[][]; cell: Cell; onCell: (c: Cell) => void }) {
  return (
    <div className="grid grid-cols-[auto_repeat(3,minmax(0,1fr))] gap-1 text-xs" role="group" aria-label="Open causes by likelihood and impact">
      {[3, 2, 1].map((l) => (
        <div key={l} className="contents">
          <span className="flex items-center justify-end pr-1 text-slate-400">{SCALE[l - 1]}</span>
          {[1, 2, 3].map((i) => {
            const n = grid[l - 1]?.[i - 1] ?? 0
            const band = riskBand(l * i)
            const on = cell?.l === l && cell?.i === i
            return (
              <button key={i} type="button" aria-pressed={on} onClick={() => onCell(on ? null : { l, i })}
                aria-label={`Likelihood ${SCALE[l - 1]}, impact ${SCALE[i - 1]}: ${n} open cause${n === 1 ? '' : 's'}`}
                className={`flex h-12 items-center justify-center rounded border font-mono text-base font-semibold ${band.cell} ${on ? 'ring-2 ring-accent-400' : ''} ${n ? 'text-slate-100' : 'text-slate-500'}`}>
                {n || '·'}
              </button>
            )
          })}
        </div>
      ))}
      <span />
      {[1, 2, 3].map((i) => <span key={i} className="text-center text-slate-400">{SCALE[i - 1]}</span>)}
      <span />
      <span className="col-span-3 text-center text-[11px] uppercase tracking-wide text-slate-500">Impact →</span>
    </div>
  )
}

function WatchForm({ investigationId, cause, onDone }: { investigationId: string; cause: PremortemCause; onDone: (p: Premortem, msg: string) => void }) {
  const problems = useLoad(() => api.intel.problems(), [])
  const [problem, setProblem] = useState('')
  const [weight, setWeight] = useState(2)
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { onDone(await api.foresight.watchCause(investigationId, cause.id, { problem_id: problem, weight }), 'Signpost added to the warning board.') }
    catch (err) { setError(errorText(err, 'Not added.')) }
  }
  return (
    <form onSubmit={submit} aria-label={`Watch: ${cause.signpost}`} className="mt-2 grid gap-2 sm:grid-cols-[1fr_auto_auto] sm:items-end">
      <Field label="Warning board"><select className={inputClass} value={problem} onChange={(e) => setProblem(e.target.value)} required>
        <option value="">Choose a board</option>{(problems.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
      </select></Field>
      <Field label="Weight"><select className={inputClass} value={weight} onChange={(e) => setWeight(Number(e.target.value))}>
        <option value={1}>1 (minor)</option><option value={2}>2</option><option value={3}>3 (key)</option>
      </select></Field>
      <Button type="submit" disabled={!problem}>Watch</Button>
      {error && <p role="alert" className="text-sm text-status-critical sm:col-span-3">{error}</p>}
    </form>
  )
}

function CauseItem({ investigationId, c, editable, onDone }: { investigationId: string; c: PremortemCause; editable: boolean; onDone: (p: Premortem, msg: string) => void }) {
  const [editing, setEditing] = useState(false)
  const [watching, setWatching] = useState(false)
  const [f, setF] = useState({ mitigation: c.mitigation, signpost: c.signpost, status: c.status as CauseStatus })
  const [error, setError] = useState<string | null>(null)
  const band = riskBand(c.risk)
  const st = CAUSE_STATUS[c.status]
  async function save(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { onDone(await api.foresight.updateCause(investigationId, c.id, { mitigation: f.mitigation.trim(), signpost: f.signpost.trim(), status: f.status }), 'Cause saved.'); setEditing(false) }
    catch (err) { setError(errorText(err, 'Not saved.')) }
  }
  async function remove() {
    if (!window.confirm('Delete this cause?')) return
    try { onDone(await api.foresight.deleteCause(investigationId, c.id), 'Cause deleted.') } catch (err) { setError(errorText(err, 'Not deleted.')) }
  }
  return (
    <li className={`py-3 ${c.status !== 'open' ? 'opacity-75' : ''}`}>
      <div className="flex flex-wrap items-start gap-2">
        <span className={`rounded border px-1.5 py-0.5 font-mono text-xs font-semibold ${band.cell} ${band.text}`} title={`Likelihood ${c.likelihood} × impact ${c.impact}`}>
          <span className="sr-only">Risk </span>{c.risk}<span className="sr-only"> of 9, {band.label}</span>
        </span>
        <p className="min-w-0 flex-1 text-sm text-slate-100">{c.text}</p>
        <span className={`rounded border px-1.5 py-0.5 text-[11px] ${st.tone}`}>{st.label}</span>
      </div>
      <p className="mt-1 text-xs text-slate-400">{categoryLabel(c.category)} · likelihood {SCALE[c.likelihood - 1].toLowerCase()}, impact {SCALE[c.impact - 1].toLowerCase()}{c.author_name ? ` · ${c.author_name}` : ''}</p>
      {!editing && (
        <dl className="mt-1 grid gap-x-3 gap-y-0.5 text-xs sm:grid-cols-[auto_1fr]">
          <dt className="text-slate-400">Mitigation</dt><dd className={c.mitigation ? 'text-slate-200' : c.risk >= 6 && c.status === 'open' ? 'text-status-critical' : 'text-slate-500'}>{c.mitigation || (c.risk >= 6 && c.status === 'open' ? 'None yet: a high risk with no mitigation' : 'None yet')}</dd>
          <dt className="text-slate-400">Signpost</dt><dd className="text-slate-200">{c.signpost || <span className="text-slate-500">None yet</span>}
            {c.indicator && <> · <Link to={`/warnings/${c.indicator.problem_id}`} className="text-accent-400 hover:underline">watched on the warning board</Link> ({c.indicator.status.replace('_', ' ')})</>}</dd>
        </dl>
      )}
      {editing && (
        <form onSubmit={save} aria-label={`Edit cause: ${c.text}`} className="mt-2 grid gap-2 sm:grid-cols-2">
          <Field label="Mitigation"><input className={inputClass} value={f.mitigation} onChange={(e) => setF({ ...f, mitigation: e.target.value })} maxLength={1000} /></Field>
          <Field label="Signpost (what would show it happening)"><input className={inputClass} value={f.signpost} onChange={(e) => setF({ ...f, signpost: e.target.value })} maxLength={500} /></Field>
          <Field label="Status"><select className={inputClass} value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as CauseStatus })}>
            {Object.entries(CAUSE_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select></Field>
          <div className="flex items-end gap-2"><Button type="submit">Save</Button><Button variant="secondary" onClick={() => setEditing(false)}>Cancel</Button></div>
        </form>
      )}
      {editable && !editing && (
        <div className="mt-1 flex flex-wrap gap-3 text-xs">
          <button type="button" className="min-h-6 text-accent-400 hover:underline" onClick={() => setEditing(true)} aria-label={`Edit cause: ${c.text}`}>Edit</button>
          {c.signpost && !c.indicator && c.status === 'open' && <button type="button" className="min-h-6 text-accent-400 hover:underline" onClick={() => setWatching(!watching)} aria-expanded={watching}>Watch on a warning board</button>}
          <button type="button" className="min-h-6 text-status-critical hover:underline" onClick={remove} aria-label={`Delete cause: ${c.text}`}>Delete</button>
        </div>
      )}
      {watching && !c.indicator && <WatchForm investigationId={investigationId} cause={c} onDone={(p, m) => { setWatching(false); onDone(p, m) }} />}
      {error && <p role="alert" className="mt-1 text-sm text-status-critical">{error}</p>}
    </li>
  )
}

/** Pre-mortem: assume the assessment proved wrong, list why, rate each cause, mitigate it and watch for it. */
export function PremortemCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const loaded = useLoad(() => api.foresight.premortem(investigationId), [investigationId])
  const [latest, setLatest] = useState<Premortem | null>(null)
  const data = latest ?? (loaded.data && Array.isArray(loaded.data.causes) ? loaded.data : null)
  const [cell, setCell] = useState<Cell>(null)
  const [f, setF] = useState({ text: '', category: 'evidence' as CauseCategory, likelihood: 2, impact: 2, signpost: '', mitigation: '' })
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const done = (p: Premortem, msg: string) => { setLatest(p); setStatus(msg) }
  const shown = (data?.causes ?? []).filter((c) => !cell || (c.status === 'open' && c.likelihood === cell.l && c.impact === cell.i))
  const s = data?.summary

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      done(await api.foresight.addCause(investigationId, { ...f, text: f.text.trim(), signpost: f.signpost.trim(), mitigation: f.mitigation.trim() }), 'Cause added.')
      setF((x) => ({ ...x, text: '', signpost: '', mitigation: '' }))
    } catch (err) { setError(errorText(err, 'Not added.')) }
  }

  return (
    <Card>
      <h2 className="text-sm font-semibold text-slate-200">Pre-mortem</h2>
      <p className="mt-1 text-sm italic text-slate-300">Imagine it is six months from now and this case's assessment has proved wrong. What went wrong?</p>
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={loaded.loading && !data} error={loaded.error}>
        {data && s && (
          <>
            <div className="mt-3 grid gap-4 md:grid-cols-[minmax(0,16rem)_1fr]">
              <div>
                <p className="mb-1 text-[11px] uppercase tracking-wide text-slate-500">Likelihood ↑</p>
                <HeatGrid grid={s.grid} cell={cell} onCell={setCell} />
              </div>
              <div className="content-start">
              <dl className="grid grid-cols-2 gap-2 text-center sm:grid-cols-4 md:grid-cols-2 lg:grid-cols-4">
                {[['Open', s.open, ''], ['High risk', s.high, s.high ? 'text-status-critical' : ''], ['High, unmitigated', s.unmitigated_high, s.unmitigated_high ? 'text-status-critical' : ''], ['Watched', s.watched, '']].map(([label, n, tone]) => (
                  <div key={label as string} className="flex flex-col-reverse rounded border border-charcoal-700 p-2">
                    <dt className="text-[11px] text-slate-400">{label}</dt>
                    <dd className={`font-mono text-xl font-semibold text-slate-100 ${tone}`}>{n}</dd>
                  </div>
                ))}
              </dl>
              {s.categories.length > 0 && <p className="mt-2 text-xs text-slate-400">Most causes: {s.categories.slice(0, 3).map((c) => `${categoryLabel(c.category)} (${c.count})`).join(', ')}</p>}
              </div>
            </div>
            {cell && <p className="mt-2 text-xs text-slate-300">Showing open causes with likelihood {SCALE[cell.l - 1].toLowerCase()} and impact {SCALE[cell.i - 1].toLowerCase()}. <button type="button" className="min-h-6 text-accent-400 hover:underline" onClick={() => setCell(null)}>Show all</button></p>}
            {data.causes.length === 0
              ? <p className="mt-3 text-sm text-slate-300">No causes yet. Write down every way this could have gone wrong, then rate them.</p>
              : <ul aria-label="Causes" className="mt-2 divide-y divide-charcoal-700">{shown.map((c) => <CauseItem key={`${c.id}-${c.updated_at}`} investigationId={investigationId} c={c} editable={editable} onDone={done} />)}</ul>}
            {editable && (
              <form onSubmit={add} aria-label="Add a cause" className="mt-3 grid gap-2 border-t border-charcoal-700 pt-3 sm:grid-cols-2 lg:grid-cols-4 lg:items-end">
                <div className="sm:col-span-2 lg:col-span-4"><Field label="What went wrong?"><input className={inputClass} value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} maxLength={1000} required placeholder="e.g. The key informant was feeding us what we wanted to hear" /></Field></div>
                <Field label="Category"><select className={inputClass} value={f.category} onChange={(e) => setF({ ...f, category: e.target.value as CauseCategory })}>{CATEGORIES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
                <Field label="Likelihood"><select className={inputClass} value={f.likelihood} onChange={(e) => setF({ ...f, likelihood: Number(e.target.value) })}>{SCALE.map((x, i) => <option key={x} value={i + 1}>{x}</option>)}</select></Field>
                <Field label="Impact"><select className={inputClass} value={f.impact} onChange={(e) => setF({ ...f, impact: Number(e.target.value) })}>{SCALE.map((x, i) => <option key={x} value={i + 1}>{x}</option>)}</select></Field>
                <Field label="Signpost (optional)"><input className={inputClass} value={f.signpost} onChange={(e) => setF({ ...f, signpost: e.target.value })} maxLength={500} /></Field>
                <div className="sm:col-span-2 lg:col-span-3"><Field label="Mitigation (optional)"><input className={inputClass} value={f.mitigation} onChange={(e) => setF({ ...f, mitigation: e.target.value })} maxLength={1000} /></Field></div>
                <Button type="submit" disabled={!f.text.trim()}>Add cause</Button>
                {error && <p role="alert" className="text-sm text-status-critical sm:col-span-2 lg:col-span-4">{error}</p>}
              </form>
            )}
          </>
        )}
      </LoadState>
    </Card>
  )
}
