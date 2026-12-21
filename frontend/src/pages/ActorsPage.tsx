import { PatternOfLifeCard } from '../components/argument/PatternOfLifeCard'
import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { LoadState } from '../components/investigations/InvestigationBits'
import { useLoad } from '../components/investigations/useLoad'
import { certaintyMeta, utcText } from '../components/tradecraft/tradecraftDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'
import type { ActorTimeline } from '../types/workspace'

function Timeline({ t }: { t: ActorTimeline }) {
  const conflicted = new Set(t.conflicts.flatMap((c) => [c.a_id, c.b_id]))
  const title = (id: string) => t.entries.find((e) => e.id === id)
  return (
    <Card>
      <h2 className="mb-1 text-lg font-semibold text-slate-100">{t.name}</h2>
      <p className="mb-3 text-xs text-slate-300">{t.entries.length} entr{t.entries.length === 1 ? 'y' : 'ies'} across {new Set(t.entries.map((e) => e.investigation_id)).size} case(s)</p>
      {t.conflicts.length > 0 && (
        <ul aria-label="Conflicts" className="mb-3 space-y-1">
          {t.conflicts.map((c) => {
            const a = title(c.a_id), b = title(c.b_id)
            return (
              <li key={`${c.a_id}${c.b_id}`} className="rounded-md border border-status-critical/60 bg-status-critical/10 px-3 py-2 text-sm text-status-critical">
                <span className="font-semibold">{c.cross_case ? 'Across cases: ' : ''}{c.kind === 'contradiction' ? 'Contradiction' : 'Tension'}.</span> {c.message}
                {c.cross_case && a && b && <span className="block text-xs text-slate-200">“{a.title}” in {a.investigation_title} vs “{b.title}” in {b.investigation_title}</span>}
              </li>
            )
          })}
        </ul>
      )}
      <ol aria-label={`Timeline of ${t.name}`} className="ml-1">
        {t.entries.map((e) => {
          const meta = certaintyMeta(e.certainty)
          return (
            <li key={e.id} className={`border-l-2 pb-3 pl-4 ${conflicted.has(e.id) ? 'border-status-critical' : 'border-charcoal-600'}`}>
              <p className="font-mono text-xs text-slate-400">{utcText(e.starts_at)}{e.ends_at ? ` – ${utcText(e.ends_at)}` : ''} UTC</p>
              <p className="text-sm text-slate-100">{e.title} {e.location && <span className="text-xs text-slate-300">at {e.location}</span>} <span className={`ml-1 rounded border px-1.5 py-0.5 text-[11px] ${meta.tone}`}>{meta.label}</span></p>
              <p className="text-xs"><Link to={`/investigations/${e.investigation_id}?tab=chronology`} className="text-accent-400 hover:underline">{e.investigation_title}</Link>
                {e.actors.length > 1 && <span className="text-slate-400"> · with {e.actors.filter((a) => a.trim().toLowerCase() !== t.name.toLowerCase()).join(', ')}</span>}</p>
            </li>
          )
        })}
      </ol>
    </Card>
  )
}

/** Everyone and everything named in case chronologies, across the cases you can open. */
export function ActorsPage() {
  const [params, setParams] = useSearchParams()
  const selected = params.get('actor') ?? ''
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const index = useLoad(() => api.intelSources.actors(query), [query])
  const timeline = useLoad(() => (selected ? api.intelSources.actorTimeline(selected) : Promise.resolve(null)), [selected])
  const actors = index.data?.actors ?? []
  const search = (e: FormEvent) => { e.preventDefault(); setQuery(q.trim()) }

  return (
    <div>
      <PageHeader title="Actor index" description="People, vehicles and groups named in case chronologies. Those that appear in more than one case come first; the timeline checks for contradictions across cases." />
      <div className="grid gap-4 xl:grid-cols-[2fr_3fr]">
        <Card>
          <form onSubmit={search} aria-label="Search actors" className="mb-3 flex items-end gap-2">
            <div className="flex-1"><Field label="Find an actor"><input className={inputClass} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, plate, group" /></Field></div>
            <Button type="submit" variant="secondary">Search</Button>
          </form>
          <LoadState loading={index.loading && !index.data} error={index.error}>
            {index.data && (
              <>
                <p className="mb-2 text-xs text-slate-400">{index.data.total} actor{index.data.total === 1 ? '' : 's'}; {index.data.multi_case} in more than one case.</p>
                {actors.length === 0 ? <p className="text-sm text-slate-400">No actors yet. Name who was involved when adding chronology entries.</p> : (
                  <ul aria-label="Actors" className="divide-y divide-charcoal-700">
                    {actors.map((a) => (
                      <li key={a.key}>
                        <button type="button" aria-current={selected.toLowerCase() === a.key ? 'true' : undefined}
                          className={`w-full px-2 py-2 text-left hover:bg-charcoal-700/40 ${selected.toLowerCase() === a.key ? 'bg-accent-500/10' : ''}`}
                          onClick={() => setParams({ actor: a.name })}>
                          <span className="flex flex-wrap items-baseline justify-between gap-2">
                            <span className="text-sm font-medium text-slate-100">{a.name}</span>
                            <span className={`text-xs ${a.cases.length > 1 ? 'font-semibold text-accent-400' : 'text-slate-400'}`}>{a.cases.length} case{a.cases.length === 1 ? '' : 's'} · {a.entries} entr{a.entries === 1 ? 'y' : 'ies'}</span>
                          </span>
                          {(a.places.length > 0 || a.with.length > 0) && (
                            <span className="block text-xs text-slate-400">{a.places.length > 0 && `At ${a.places.join(', ')}`}{a.places.length > 0 && a.with.length > 0 && ' · '}{a.with.length > 0 && `with ${a.with.join(', ')}`}</span>
                          )}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </LoadState>
        </Card>
        {selected ? (
          <LoadState loading={timeline.loading && !timeline.data} error={timeline.error}>
            {timeline.data && <Timeline t={timeline.data} />}
            {timeline.data && <div className="mt-4"><PatternOfLifeCard actorName={selected} /></div>}
          </LoadState>
        ) : <Card><p className="text-sm text-slate-300">Choose an actor to see their timeline across cases.</p></Card>}
      </div>
    </div>
  )
}
