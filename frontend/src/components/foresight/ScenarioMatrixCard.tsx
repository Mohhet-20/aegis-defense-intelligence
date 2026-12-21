import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { Quadrant, ScenarioAxis, ScenarioMatrix } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { QUADRANT_ORDER, futureName } from './foresightDisplay'

const px = (v: number) => 100 + v * 0.92          // -100..100 → 8..192 in a 200-unit square
const py = (v: number) => 100 - v * 0.92

/** The 2x2: four futures, the centre lines, and the trajectory of plotted positions (latest emphasised). */
function MatrixPlot({ m, preview }: { m: ScenarioMatrix; preview: { x: number; y: number } | null }) {
  const [hover, setHover] = useState<number | null>(null)
  const pts = m.trajectory
  const h = hover != null ? pts[hover] : null
  return (
    <figure className="m-0">
      <div className="mx-auto grid max-w-[30rem] grid-cols-[1.5rem_minmax(0,1fr)] gap-1">
        <div className="flex flex-col items-center justify-between py-1 text-[11px] text-slate-400">
          <span className="[writing-mode:vertical-rl] rotate-180">{m.y.high}</span>
          <span className="font-semibold text-slate-300 [writing-mode:vertical-rl] rotate-180">{m.y.name} →</span>
          <span className="[writing-mode:vertical-rl] rotate-180">{m.y.low}</span>
        </div>
        <div className="relative aspect-square w-full">
          <div className="absolute inset-0 grid grid-cols-2 grid-rows-2 gap-0.5" aria-hidden="true">
            {QUADRANT_ORDER.map((q) => {
              const now = m.current === q
              return (
                <div key={q} className={`flex flex-col rounded p-2 ${q.startsWith('high') ? 'items-end text-right' : 'items-start'} ${q.endsWith('high') ? 'justify-start' : 'justify-end'} ${now ? 'bg-accent-500/15 ring-1 ring-accent-400/60' : 'bg-charcoal-700/40'}`}>
                  <span className="text-xs font-semibold text-slate-100">{futureName(m, q)}</span>
                  {now && <span className="mt-0.5 rounded bg-accent-600 px-1 text-[10px] font-semibold uppercase tracking-wide text-white">Now</span>}
                </div>
              )
            })}
          </div>
          <svg viewBox="0 0 200 200" className="absolute inset-0 h-full w-full overflow-visible" role="img"
            aria-label={pts.length ? `${pts.length} plotted position${pts.length === 1 ? '' : 's'}; now in “${m.current ? futureName(m, m.current) : ''}”` : 'No positions plotted yet'}>
            <line x1="100" y1="2" x2="100" y2="198" className="stroke-charcoal-500" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <line x1="2" y1="100" x2="198" y2="100" className="stroke-charcoal-500" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            {pts.length > 1 && (
              <polyline points={pts.map((p) => `${px(p.x)},${py(p.y)}`).join(' ')} fill="none" className="stroke-accent-400" strokeWidth="2"
                strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" opacity="0.8" />
            )}
            {pts.map((p, i) => {
              const last = i === pts.length - 1
              return (
                <g key={i} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} className="cursor-default">
                  <circle cx={px(p.x)} cy={py(p.y)} r="9" fill="transparent" />
                  <circle cx={px(p.x)} cy={py(p.y)} r={last ? 5 : 3} className={last ? 'fill-accent-400 stroke-charcoal-900' : 'fill-slate-300 stroke-charcoal-900'} strokeWidth="2" vectorEffect="non-scaling-stroke" />
                </g>
              )
            })}
            {preview && <circle cx={px(preview.x)} cy={py(preview.y)} r="5" fill="none" className="stroke-status-warning" strokeWidth="2" strokeDasharray="3 2" vectorEffect="non-scaling-stroke" />}
          </svg>
          {h && (
            <div className="pointer-events-none absolute z-10 w-56 -translate-x-1/2 rounded border border-charcoal-600 bg-charcoal-900/95 p-2 text-xs shadow-lg"
              style={{ left: `${(px(h.x) / 200) * 100}%`, top: `calc(${(py(h.y) / 200) * 100}% + 12px)` }}>
              <p className="font-semibold text-slate-100">{futureName(m, h.quadrant)}</p>
              <p className="text-slate-300">{h.note}</p>
              <p className="text-slate-500">{h.by_name}, {fmtTime(h.at).slice(0, 16)} · ({h.x}, {h.y})</p>
            </div>
          )}
        </div>
        <span />
        <div className="flex w-full justify-between text-[11px] text-slate-400">
          <span>{m.x.low}</span><span className="font-semibold text-slate-300">{m.x.name} →</span><span>{m.x.high}</span>
        </div>
      </div>
      <figcaption className="sr-only">Alternative futures for: {m.focal_question}</figcaption>
    </figure>
  )
}

function PositionForm({ investigationId, m, onDone, onPreview }: { investigationId: string; m: ScenarioMatrix; onDone: (x: ScenarioMatrix, msg: string) => void; onPreview: (p: { x: number; y: number } | null) => void }) {
  const last = m.trajectory[m.trajectory.length - 1]
  const [x, setX] = useState(last?.x ?? 0)
  const [y, setY] = useState(last?.y ?? 0)
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const move = (nx: number, ny: number) => { setX(nx); setY(ny); onPreview({ x: nx, y: ny }) }
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { const r = await api.foresight.addPosition(investigationId, m.id, { x, y, note: note.trim() }); setNote(''); onPreview(null); onDone(r, `Position plotted in “${futureName(r, r.current!)}”.`) }
    catch (err) { setError(errorText(err, 'Not plotted.')) }
  }
  return (
    <form onSubmit={submit} aria-label="Plot where things stand" className="space-y-2">
      <label className="block text-xs text-slate-300">{m.x.name}: <span className="font-mono">{x}</span> ({x >= 0 ? m.x.high : m.x.low})
        <input type="range" min={-100} max={100} step={5} value={x} onChange={(e) => move(Number(e.target.value), y)} className="mt-1 block w-full accent-accent-500" />
      </label>
      <label className="block text-xs text-slate-300">{m.y.name}: <span className="font-mono">{y}</span> ({y >= 0 ? m.y.high : m.y.low})
        <input type="range" min={-100} max={100} step={5} value={y} onChange={(e) => move(x, Number(e.target.value))} className="mt-1 block w-full accent-accent-500" />
      </label>
      <Field label="Why here? (required)"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} required placeholder="The evidence that moved it" /></Field>
      <Button type="submit" disabled={!note.trim()}>Plot position</Button>
      {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
    </form>
  )
}

function FutureEditor({ investigationId, m, q, onDone, onCancel }: { investigationId: string; m: ScenarioMatrix; q: Quadrant; onDone: (x: ScenarioMatrix, msg: string) => void; onCancel: () => void }) {
  const cur = m.quadrants[q]
  const [title, setTitle] = useState(cur.title)
  const [narrative, setNarrative] = useState(cur.narrative)
  const [signposts, setSignposts] = useState(cur.signposts.join('\n'))
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const r = await api.foresight.updateMatrix(investigationId, m.id, { quadrants: { [q]: { title: title.trim(), narrative: narrative.trim(), signposts: signposts.split('\n').map((s) => s.trim()).filter(Boolean) } } })
      onDone(r, 'Future saved.')
    } catch (err) { setError(errorText(err, 'Not saved.')) }
  }
  return (
    <form onSubmit={submit} aria-label={`Edit future: ${futureName(m, q)}`} className="mt-2 space-y-2">
      <Field label="Name"><input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} /></Field>
      <Field label="Narrative"><textarea className={inputClass} rows={3} value={narrative} onChange={(e) => setNarrative(e.target.value)} maxLength={3000} /></Field>
      <Field label="Signposts (one per line)"><textarea className={inputClass} rows={3} value={signposts} onChange={(e) => setSignposts(e.target.value)} /></Field>
      <div className="flex gap-2"><Button type="submit">Save</Button><Button variant="secondary" onClick={onCancel}>Cancel</Button></div>
      {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
    </form>
  )
}

function Matrix({ investigationId, m, editable, onChange, onDelete }: { investigationId: string; m: ScenarioMatrix; editable: boolean; onChange: (x: ScenarioMatrix, msg: string) => void; onDelete: () => void }) {
  const [preview, setPreview] = useState<{ x: number; y: number } | null>(null)
  const [editing, setEditing] = useState<Quadrant | null>(null)
  const done = (x: ScenarioMatrix, msg: string) => { setEditing(null); onChange(x, msg) }
  return (
    <div>
      <h3 className="text-base font-semibold text-slate-100">{m.focal_question}</h3>
      {m.drift && (
        <p className={`mt-1 text-xs ${m.drift.crossed ? 'font-semibold text-status-warning' : 'text-slate-400'}`}>
          {m.drift.crossed ? `Crossed from “${futureName(m, m.drift.from_quadrant)}” into “${futureName(m, m.drift.to_quadrant)}” at the last update.` : `Moved ${m.drift.distance} points within “${futureName(m, m.drift.to_quadrant)}” at the last update.`}
        </p>
      )}
      <div className="mt-3 grid gap-4 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <MatrixPlot m={m} preview={preview} />
        {editable ? <PositionForm key={m.trajectory.length} investigationId={investigationId} m={m} onDone={onChange} onPreview={setPreview} /> : <span />}
      </div>
      <ul aria-label="Futures" className="mt-4 grid gap-3 md:grid-cols-2">
        {QUADRANT_ORDER.map((q) => {
          const f = m.quadrants[q]
          return (
            <li key={q} className={`rounded border p-3 ${m.current === q ? 'border-accent-500/70' : 'border-charcoal-700'}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h4 className="text-sm font-semibold text-slate-100">{futureName(m, q)}{m.current === q && <span className="ml-2 text-xs font-normal text-accent-400">where things stand now</span>}</h4>
                {editable && editing !== q && <button type="button" className="min-h-6 text-xs text-accent-400 hover:underline" onClick={() => setEditing(q)} aria-label={`Edit future: ${futureName(m, q)}`}>Edit</button>}
              </div>
              <p className="text-[11px] text-slate-500">{m.x.name}: {q.startsWith('high') ? m.x.high : m.x.low} · {m.y.name}: {q.endsWith('high') ? m.y.high : m.y.low}</p>
              {editing === q ? <FutureEditor investigationId={investigationId} m={m} q={q} onDone={done} onCancel={() => setEditing(null)} /> : (
                <>
                  {f.narrative ? <p className="mt-1 whitespace-pre-wrap text-sm text-slate-200">{f.narrative}</p> : <p className="mt-1 text-xs text-slate-500">No narrative yet.</p>}
                  {f.signposts.length > 0 && <ul className="mt-1 list-disc pl-5 text-xs text-slate-300">{f.signposts.map((s, i) => <li key={i}>{s}</li>)}</ul>}
                </>
              )}
            </li>
          )
        })}
      </ul>
      {m.trajectory.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-xs text-accent-400">Positions as a table ({m.trajectory.length})</summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400"><tr><th className="py-1 pr-2">When</th><th className="pr-2">{m.x.name}</th><th className="pr-2">{m.y.name}</th><th className="pr-2">Future</th><th className="pr-2">Why</th><th>By</th></tr></thead>
              <tbody className="text-slate-200">
                {[...m.trajectory].reverse().map((p, i) => (
                  <tr key={i} className="border-t border-charcoal-700"><td className="py-1 pr-2">{fmtTime(p.at).slice(0, 16)}</td><td className="pr-2 font-mono">{p.x}</td><td className="pr-2 font-mono">{p.y}</td><td className="pr-2">{futureName(m, p.quadrant)}</td><td className="pr-2">{p.note}</td><td>{p.by_name}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      {editable && <div className="mt-3"><button type="button" className="min-h-6 text-xs text-status-critical hover:underline" onClick={onDelete}>Delete this matrix</button></div>}
    </div>
  )
}

const EMPTY_AXIS: ScenarioAxis = { name: '', low: '', high: '' }

/** Alternative futures: two key uncertainties make four futures; plot where things stand as evidence arrives. */
export function ScenarioMatrixCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const loaded = useLoad(() => api.foresight.matrices(investigationId), [investigationId])
  const [list, setList] = useState<ScenarioMatrix[] | null>(null)
  const items = list ?? (Array.isArray(loaded.data) ? loaded.data : [])
  const [selected, setSelected] = useState<string | null>(null)
  const current = items.find((m) => m.id === selected) ?? items[0]
  const [creating, setCreating] = useState(false)
  const [f, setF] = useState({ q: '', x: EMPTY_AXIS, y: EMPTY_AXIS })
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const replace = (m: ScenarioMatrix, msg: string) => { setList(items.map((x) => (x.id === m.id ? m : x))); setStatus(msg) }
  const ready = f.q.trim() && [f.x, f.y].every((a) => a.name.trim() && a.low.trim() && a.high.trim())

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const trim = (a: ScenarioAxis) => ({ name: a.name.trim(), low: a.low.trim(), high: a.high.trim() })
    try {
      const m = await api.foresight.createMatrix(investigationId, { focal_question: f.q.trim(), x: trim(f.x), y: trim(f.y) })
      setList([...items, m]); setSelected(m.id); setCreating(false); setF({ q: '', x: EMPTY_AXIS, y: EMPTY_AXIS }); setStatus('Matrix created.')
    } catch (err) { setError(errorText(err, 'Not created.')) }
  }
  async function remove(m: ScenarioMatrix) {
    if (!window.confirm(`Delete the matrix “${m.focal_question}” and its positions?`)) return
    try { await api.foresight.deleteMatrix(investigationId, m.id); setList(items.filter((x) => x.id !== m.id)); setSelected(null); setStatus('Matrix deleted.') }
    catch (err) { setError(errorText(err, 'Not deleted.')) }
  }
  const axisFields = (which: 'x' | 'y', label: string) => (
    <fieldset className="grid gap-2 sm:grid-cols-3">
      <legend className="mb-1 text-xs font-medium text-slate-300">{label}</legend>
      {(['name', 'low', 'high'] as const).map((k) => (
        <Field key={k} label={k === 'name' ? `${label}: uncertainty` : `${label}: ${k} end`}>
          <input className={inputClass} value={f[which][k]} maxLength={120} required onChange={(e) => setF({ ...f, [which]: { ...f[which], [k]: e.target.value } })}
            placeholder={k === 'name' ? (which === 'x' ? 'e.g. Intent' : 'e.g. Capability') : k === 'low' ? (which === 'x' ? 'Opportunistic' : 'Crude') : (which === 'x' ? 'Directed' : 'Capable')} />
        </Field>
      ))}
    </fieldset>
  )

  return (
    <Card>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Alternative futures</h2>
        {items.length > 1 && (
          <div role="group" aria-label="Matrices" className="flex flex-wrap gap-1">
            {items.map((m, i) => <button key={m.id} type="button" aria-pressed={current?.id === m.id} onClick={() => setSelected(m.id)} title={m.focal_question}
              className={`min-h-7 rounded border px-2 text-xs ${current?.id === m.id ? 'border-accent-500 bg-accent-600 text-white' : 'border-charcoal-600 text-slate-300'}`}>Matrix {i + 1}</button>)}
          </div>
        )}
      </div>
      <p role="status" className="sr-only">{status}</p>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <LoadState loading={loaded.loading && !list && !loaded.data} error={loaded.error}>
        {current ? <Matrix key={current.id} investigationId={investigationId} m={current} editable={editable} onChange={replace} onDelete={() => remove(current)} />
          : <p className="text-sm text-slate-300">No matrix yet. Pick the two uncertainties that matter most and least predictable for this case; their ends make four futures to watch.</p>}
      </LoadState>
      {editable && !creating && <div className="mt-3"><Button variant="secondary" onClick={() => setCreating(true)}>New matrix</Button></div>}
      {creating && (
        <form onSubmit={create} aria-label="New alternative futures matrix" className="mt-3 space-y-3 border-t border-charcoal-700 pt-3">
          <Field label="Focal question"><input className={inputClass} value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} maxLength={500} required placeholder="e.g. What will the perimeter probing become over the next six months?" /></Field>
          {axisFields('x', 'Horizontal axis')}
          {axisFields('y', 'Vertical axis')}
          <div className="flex gap-2"><Button type="submit" disabled={!ready}>Create matrix</Button><Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button></div>
        </form>
      )}
    </Card>
  )
}
