import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { ArgumentKind, ArgumentMapData, ArgumentNode } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { Button, Card, inputClass } from '../ui/Primitives'
import { CHILDREN, KIND_META, STRENGTH, VERDICT } from './argumentDisplay'

type Ctx = {
  investigationId: string
  editable: boolean
  kids: Map<string | null, ArgumentNode[]>
  flagged: Set<string>
  ungrounded: Set<string>
  evidence: { id: string; title: string }[]
  onMap: (m: ArgumentMapData, msg: string) => void
}

function AddForm({ ctx, parent, kind, onDone }: { ctx: Ctx; parent: ArgumentNode | null; kind: ArgumentKind; onDone: () => void }) {
  const [text, setText] = useState('')
  const [ev, setEv] = useState('')
  const [strength, setStrength] = useState(2)
  const [error, setError] = useState<string | null>(null)
  const label = `Add ${KIND_META[kind].label.toLowerCase()}${parent ? ` to: ${parent.text.slice(0, 40) || parent.evidence_title || ''}` : ''}`
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      ctx.onMap(await api.arguments.add(ctx.investigationId, { kind, parent_id: parent?.id ?? null, text: text.trim(), evidence_id: ev || null, strength }), `${KIND_META[kind].label} added.`)
      onDone()
    } catch (err) { setError(errorText(err, 'Not added.')) }
  }
  return (
    <form onSubmit={submit} aria-label={label} className="mt-2 grid gap-2 sm:grid-cols-[1fr_auto_auto] sm:items-end">
      {kind === 'evidence' ? (
        <select aria-label="Evidence item" className={inputClass} value={ev} onChange={(e) => setEv(e.target.value)} required>
          <option value="">Choose evidence on this case</option>{ctx.evidence.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}
        </select>
      ) : <input aria-label={`${KIND_META[kind].label} text`} className={inputClass} value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} required autoFocus
          placeholder={kind === 'claim' ? 'What do we conclude?' : kind === 'reason' ? 'Why it is true' : kind === 'objection' ? 'Why it may be wrong' : 'Why the objection fails'} />}
      {(kind === 'reason' || kind === 'objection') ? (
        <select aria-label="Strength" className={inputClass} value={strength} onChange={(e) => setStrength(Number(e.target.value))}>
          {STRENGTH.map((s, i) => <option key={s} value={i + 1}>{s}</option>)}
        </select>
      ) : <span />}
      <div className="flex gap-2"><Button type="submit" disabled={kind === 'evidence' ? !ev : !text.trim()}>Add</Button><Button variant="secondary" onClick={onDone}>Cancel</Button></div>
      {error && <p role="alert" className="text-sm text-status-critical sm:col-span-3">{error}</p>}
    </form>
  )
}

function NodeView({ ctx, n }: { ctx: Ctx; n: ArgumentNode }) {
  const [adding, setAdding] = useState<ArgumentKind | null>(null)
  const [error, setError] = useState<string | null>(null)
  const meta = KIND_META[n.kind]
  const children = ctx.kids.get(n.id) ?? []
  const name = n.text || n.evidence_title || meta.label
  async function remove() {
    if (!window.confirm(children.length ? `Delete “${name.slice(0, 60)}” and everything under it?` : `Delete “${name.slice(0, 60)}”?`)) return
    try { ctx.onMap(await api.arguments.remove(ctx.investigationId, n.id), 'Deleted.') } catch (err) { setError(errorText(err, 'Not deleted.')) }
  }
  return (
    <li className={`border-l-4 pl-3 ${meta.border}`}>
      <div className="rounded py-1">
        <div className="flex flex-wrap items-baseline gap-2">
          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${meta.badge}`}>{meta.label}</span>
          {n.kind === 'evidence'
            ? <span className="text-sm text-slate-100">{n.evidence_title}{n.evidence_grade && <span className="ml-1 rounded border border-charcoal-600 px-1 font-mono text-[11px] text-slate-300">{n.evidence_grade}</span>}</span>
            : <span className={`text-sm ${n.kind === 'claim' ? 'font-semibold' : ''} ${n.standing ? 'text-slate-100' : 'text-slate-300 line-through decoration-slate-400'}`}>{n.text}</span>}
          {(n.kind === 'reason' || n.kind === 'objection') && <span className="text-[11px] text-slate-400">{STRENGTH[n.strength - 1].toLowerCase()}</span>}
          {!n.standing && n.kind !== 'claim' && <span className="text-[11px] text-slate-400">answered</span>}
          {ctx.flagged.has(n.id) && <span className="text-[11px] font-semibold text-status-critical">unanswered</span>}
          {ctx.ungrounded.has(n.id) && <span className="text-[11px] font-semibold text-status-warning">rests on nothing yet</span>}
        </div>
        {ctx.editable && !adding && (
          <div className="mt-0.5 flex flex-wrap gap-3 text-xs">
            {CHILDREN[n.kind].map((k) => (
              <button key={k} type="button" className="min-h-6 text-accent-400 hover:underline" onClick={() => setAdding(k)}
                aria-label={`Add ${KIND_META[k].label.toLowerCase()} to: ${name.slice(0, 60)}`}>+ {KIND_META[k].label}</button>
            ))}
            <button type="button" className="min-h-6 text-status-critical hover:underline" onClick={remove} aria-label={`Delete: ${name.slice(0, 60)}`}>Delete</button>
          </div>
        )}
        {adding && <AddForm ctx={ctx} parent={n} kind={adding} onDone={() => setAdding(null)} />}
        {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
      </div>
      {children.length > 0 && <ul className="mt-1 space-y-1">{children.map((c) => <NodeView key={c.id} ctx={ctx} n={c} />)}</ul>}
    </li>
  )
}

/** Argument map: each claim with the reasons for it, the objections against it, rebuttals and evidence. What an
 *  unanswered objection knocks down is shown struck through, and each claim gets a verdict. */
export function ArgumentMapCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const loaded = useLoad(() => api.arguments.map(investigationId), [investigationId])
  const evidence = useLoad(() => (editable ? api.workspace.evidence(investigationId) : Promise.resolve([])), [investigationId, editable])
  const [latest, setLatest] = useState<ArgumentMapData | null>(null)
  const data = latest ?? (loaded.data && Array.isArray(loaded.data.nodes) ? loaded.data : null)
  const [adding, setAdding] = useState(false)
  const [status, setStatus] = useState<string | null>(null)
  const kids = new Map<string | null, ArgumentNode[]>()
  for (const n of data?.nodes ?? []) kids.set(n.parent_id, [...(kids.get(n.parent_id) ?? []), n])
  const ctx: Ctx = {
    investigationId, editable, kids,
    flagged: new Set(data?.claims.flatMap((c) => c.unanswered_objections) ?? []),
    ungrounded: new Set(data?.claims.flatMap((c) => c.ungrounded_reasons) ?? []),
    evidence: (Array.isArray(evidence.data) ? evidence.data : []).map((e) => ({ id: e.id, title: e.title })),
    onMap: (m, msg) => { setLatest(m); setStatus(msg) },
  }
  const verdicts = new Map(data?.claims.map((c) => [c.id, c]) ?? [])
  return (
    <Card>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Argument map</h2>
        <p className="text-xs text-slate-400">An objection stands until it is rebutted; whatever it attacks falls while it stands.</p>
      </div>
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={loaded.loading && !data} error={loaded.error}>
        {data && (
          (kids.get(null) ?? []).length === 0
            ? <p className="text-sm text-slate-300">No claims mapped. Start with the case's main conclusion, then add the reasons for it and every objection you can think of.</p>
            : (
              <ul aria-label="Claims" className="space-y-4">
                {(kids.get(null) ?? []).map((c) => {
                  const v = verdicts.get(c.id)
                  const vm = VERDICT[v?.verdict ?? 'unsupported']
                  return (
                    <li key={c.id} className="rounded border border-charcoal-700 p-3">
                      <p className="mb-1 flex flex-wrap items-center gap-2 text-xs">
                        <span className={`rounded border px-1.5 py-0.5 font-semibold ${vm.tone}`}>{vm.label}</span>
                        {v && <span className="text-slate-400">{v.standing_reasons} reason{v.standing_reasons === 1 ? '' : 's'} standing · {v.standing_objections} objection{v.standing_objections === 1 ? '' : 's'} standing{v.unanswered_objections.length ? ` · ${v.unanswered_objections.length} unanswered` : ''}</span>}
                      </p>
                      <ul><NodeView ctx={ctx} n={c} /></ul>
                    </li>
                  )
                })}
              </ul>
            )
        )}
      </LoadState>
      {editable && !adding && <div className="mt-3"><Button variant="secondary" onClick={() => setAdding(true)}>New claim</Button></div>}
      {adding && <AddForm ctx={ctx} parent={null} kind="claim" onDone={() => setAdding(false)} />}
    </Card>
  )
}
