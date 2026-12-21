import { PatternOfLifeCard } from '../argument/PatternOfLifeCard'
import { Fragment, useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { Chronology, ChronologyCertainty, ChronologyEntry } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { CERTAINTIES, certaintyMeta, hoursText, localToIso, utcText } from './tradecraftDisplay'

const DOT: Record<ChronologyCertainty, string> = { confirmed: 'bg-status-good', reported: 'bg-accent-500', inferred: 'bg-status-warning' }

/** The whole span on one line: dots for moments, bars for windows; conflicting entries are ringed. */
function Strip({ data, conflicted }: { data: Chronology; conflicted: Set<string> }) {
  if (!data.span || data.entries.length < 2) return null
  const from = Date.parse(data.span.from)
  const width = Math.max(1, Date.parse(data.span.to) - from)
  const pos = (iso: string) => ((Date.parse(iso) - from) / width) * 100
  return (
    <div className="mb-4">
      <div className="relative h-8 rounded-md bg-charcoal-900/60" aria-hidden="true">
        <span className="absolute inset-x-2 top-1/2 h-px bg-charcoal-600" />
        {data.entries.map((e) => {
          const left = `calc(${pos(e.starts_at)}% * 0.96 + 2%)`
          const ring = conflicted.has(e.id) ? 'ring-2 ring-status-critical' : ''
          return e.ends_at ? (
            <span key={e.id} title={e.title} className={`absolute top-1/2 h-2 -translate-y-1/2 rounded-full opacity-80 ${DOT[e.certainty]} ${ring}`}
              style={{ left, width: `max(0.5rem, calc(${pos(e.ends_at) - pos(e.starts_at)}% * 0.96))` }} />
          ) : (
            <span key={e.id} title={e.title} className={`absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ${DOT[e.certainty]} ${ring}`} style={{ left }} />
          )
        })}
      </div>
      <div className="mt-1 flex justify-between text-[11px] text-slate-400"><span>{utcText(data.span.from)} UTC</span><span>{utcText(data.span.to)} UTC</span></div>
      <ul className="mt-1 flex flex-wrap gap-3 text-[11px] text-slate-300" aria-label="Key">
        {CERTAINTIES.map((c) => <li key={c.key} className="flex items-center gap-1"><span aria-hidden="true" className={`h-2 w-2 rounded-full ${DOT[c.key]}`} />{c.label}</li>)}
        {conflicted.size > 0 && <li className="flex items-center gap-1"><span aria-hidden="true" className="h-2 w-2 rounded-full ring-2 ring-status-critical" />In conflict</li>}
      </ul>
    </div>
  )
}

function EntryRow({ e, data, editable, investigationId, onData }: { e: ChronologyEntry; data: Chronology; editable: boolean; investigationId: string; onData: (d: Chronology, msg: string) => void }) {
  const conflicts = data.conflicts.filter((c) => c.a_id === e.id || c.b_id === e.id)
  const other = (id: string) => data.entries.find((x) => x.id === id)?.title ?? 'another entry'
  const unsupported = data.unsupported.includes(e.id)
  const meta = certaintyMeta(e.certainty)
  const [error, setError] = useState<string | null>(null)
  async function act(fn: () => Promise<Chronology>, msg: string) {
    setError(null)
    try { onData(await fn(), msg) } catch (err) { setError(errorText(err, 'The change was not saved.')) }
  }
  return (
    <li className={`relative border-l-2 pb-3 pl-4 ${conflicts.length ? 'border-status-critical' : 'border-charcoal-600'}`}>
      <span aria-hidden="true" className={`absolute -left-[5px] top-1.5 h-2 w-2 rounded-full ${DOT[e.certainty]}`} />
      <p className="font-mono text-xs text-slate-400">{utcText(e.starts_at)}{e.ends_at ? ` – ${utcText(e.ends_at)}` : ''} UTC{e.ends_at && <span className="font-sans"> (sometime between)</span>}</p>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-medium text-slate-100">{e.title}</h3>
        <span className={`rounded border px-1.5 py-0.5 text-[11px] ${meta.tone}`}>{meta.label}</span>
        {e.location && <span className="text-xs text-slate-300">at {e.location}</span>}
      </div>
      {e.detail && <p className="mt-0.5 text-xs text-slate-300">{e.detail}</p>}
      {(e.actors.length > 0 || e.evidence_title || e.evidence_hidden) && (
        <p className="mt-1 flex flex-wrap gap-1 text-[11px]">
          {e.actors.map((a) => <span key={a} className="rounded-full border border-charcoal-600 px-2 py-0.5 text-slate-200">{a}</span>)}
          {e.evidence_title && <span className="text-slate-400">Evidence: {e.evidence_title}</span>}
          {e.evidence_hidden && <span className="text-slate-400">Evidence: restricted</span>}
        </p>
      )}
      {conflicts.map((c) => (
        <p key={`${c.a_id}${c.b_id}`} className="mt-1 text-xs font-medium text-status-critical">
          {c.kind === 'contradiction' ? 'Contradiction' : 'Tension'} with “{other(c.a_id === e.id ? c.b_id : c.a_id)}”: {c.message}
        </p>
      ))}
      {unsupported && <p className="mt-1 text-xs text-status-warning">Inferred, with no evidence behind it.</p>}
      {error && <p role="alert" className="mt-1 text-xs text-status-critical">{error}</p>}
      {editable && (
        <div className="mt-1 flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-1 text-slate-400">Certainty
            <select aria-label={`Certainty of ${e.title}`} className="rounded border border-charcoal-600 bg-charcoal-900 px-1 py-0.5 text-slate-200" value={e.certainty}
              onChange={(ev) => act(() => api.tradecraft.updateEntry(investigationId, e.id, { certainty: ev.target.value }), `${e.title}: ${ev.target.value}.`)}>
              {CERTAINTIES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
          </label>
          <button type="button" aria-label={`Remove ${e.title}`} className="min-h-6 text-status-critical hover:underline"
            onClick={() => act(() => api.tradecraft.deleteEntry(investigationId, e.id), `${e.title} removed.`)}>Remove</button>
        </div>
      )}
    </li>
  )
}

/** The case chronology: what happened when, how sure we are, and where the story does not hold together. */
export function ChronologyTab({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const loaded = useLoad(() => api.tradecraft.chronology(investigationId), [investigationId])
  const evidence = useLoad(() => api.workspace.evidence(investigationId), [investigationId])
  const [latest, setLatest] = useState<Chronology | null>(null)
  const data = latest ?? loaded.data
  const [status, setStatus] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [f, setF] = useState({ title: '', starts: '', ends: '', certainty: 'reported', actors: '', location: '', evidence: '', detail: '' })
  const set = (k: keyof typeof f) => (ev: { target: { value: string } }) => setF((x) => ({ ...x, [k]: ev.target.value }))
  const conflicted = new Set((data?.conflicts ?? []).flatMap((c) => [c.a_id, c.b_id]))
  const gapAfter = new Map((data?.gaps ?? []).map((g) => [g.after_id, g]))

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      setLatest(await api.tradecraft.addEntry(investigationId, {
        title: f.title.trim(), detail: f.detail.trim(), starts_at: localToIso(f.starts), ends_at: f.ends ? localToIso(f.ends) : null,
        certainty: f.certainty, actors: f.actors.split(',').map((a) => a.trim()).filter(Boolean), location: f.location.trim(), evidence_id: f.evidence || null,
      }))
      setF((x) => ({ ...x, title: '', ends: '', detail: '', evidence: '' }))
      setStatus(`${f.title.trim()} added.`)
    } catch (err) { setError(errorText(err, 'The entry was not saved.')) }
  }

  return (
    <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
      <Card>
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold text-slate-100">Chronology</h2>
          {data && data.entries.length > 0 && (
            <p className="text-xs text-slate-300">{data.entries.length} entries · <span className={data.conflicts.length ? 'font-semibold text-status-critical' : ''}>{data.conflicts.length} conflict{data.conflicts.length === 1 ? '' : 's'}</span> · {data.unsupported.length} unsupported inference{data.unsupported.length === 1 ? '' : 's'}</p>
          )}
        </div>
        <p role="status" className="sr-only">{status}</p>
        <LoadState loading={loaded.loading && !data} error={loaded.error}>
          {data && (data.entries.length === 0 ? <p className="text-sm text-slate-400">No entries yet. Add what happened, when, and how sure you are; conflicts and gaps are found for you.</p> : (
            <>
              <Strip data={data} conflicted={conflicted} />
              <ol aria-label="Chronology entries" className="ml-1">
                {data.entries.map((e) => (
                  <Fragment key={e.id}>
                    <EntryRow e={e} data={data} editable={editable} investigationId={investigationId} onData={(d, m) => { setLatest(d); setStatus(m) }} />
                    {gapAfter.has(e.id) && (
                      <li className="mb-3 ml-4 rounded border border-dashed border-charcoal-500 px-3 py-1 text-xs text-slate-300">
                        {hoursText(gapAfter.get(e.id)!.hours)} with nothing recorded: one of the longest gaps.
                      </li>
                    )}
                  </Fragment>
                ))}
              </ol>
            </>
          ))}
        </LoadState>
      </Card>
      {editable && (
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Add an entry</h2>
          <form onSubmit={add} aria-label="Add a chronology entry" className="space-y-2">
            <Field label="What happened"><input className={inputClass} value={f.title} onChange={set('title')} maxLength={300} required /></Field>
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="When (UTC)"><input type="datetime-local" className={inputClass} value={f.starts} onChange={set('starts')} required /></Field>
              <Field label="Or by (UTC, for a window)"><input type="datetime-local" className={inputClass} value={f.ends} onChange={set('ends')} /></Field>
            </div>
            <Field label="Certainty"><select className={inputClass} value={f.certainty} onChange={set('certainty')}>{CERTAINTIES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
            <Field label="Who or what was involved (comma-separated)"><input className={inputClass} value={f.actors} onChange={set('actors')} placeholder="e.g. Red van, K. Mensah" /></Field>
            <Field label="Where"><input className={inputClass} value={f.location} onChange={set('location')} maxLength={200} /></Field>
            <Field label="Rests on evidence"><select className={inputClass} value={f.evidence} onChange={set('evidence')}>
              <option value="">None</option>
              {(Array.isArray(evidence.data) ? evidence.data : []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
            </select></Field>
            <Field label="Detail (optional)"><textarea className={inputClass} rows={2} value={f.detail} onChange={set('detail')} maxLength={2000} /></Field>
            <Button type="submit" disabled={!f.title.trim() || !f.starts}>Add entry</Button>
            {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
          </form>
        </Card>
      )}
      <div className="xl:col-span-2"><PatternOfLifeCard investigationId={investigationId} tick={data?.entries.length ?? 0} /></div>
    </div>
  )
}
