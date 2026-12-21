import { useState } from 'react'
import { api } from '../../api/client'
import type { PatternOfLife } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { fmtTime, useLoad } from '../investigations/useLoad'
import { Card, inputClass } from '../ui/Primitives'
import { hh } from './argumentDisplay'

const TZ = -new Date().getTimezoneOffset()  // minutes east of UTC, as the API expects
const STEPS = ['bg-charcoal-800', 'bg-accent-500/25', 'bg-accent-500/45', 'bg-accent-500/70', 'bg-accent-500']

function step(n: number, max: number) {
  return n === 0 ? 0 : Math.min(4, Math.max(1, Math.ceil((4 * n) / max)))
}

/** Day of week by hour of day: when the activity happens, in local time; a table view for every cell. */
function Grid({ p }: { p: PatternOfLife }) {
  const max = Math.max(1, ...p.grid.flat())
  return (
    <figure className="m-0">
      <div className="relative overflow-x-auto">
        <div className="grid min-w-[36rem] grid-cols-[2.5rem_repeat(24,minmax(0,1fr))_2rem] gap-px text-[10px]" role="img"
          aria-label={`${p.total} entries by day and hour${p.peak ? `; busiest ${p.peak.day} at ${hh(p.peak.hour)}:00` : ''}`}>
          <span />
          {Array.from({ length: 24 }, (_, h) => <span key={h} className="text-center text-slate-500">{h % 3 === 0 ? hh(h) : ''}</span>)}
          <span />
          {p.days.map((d, di) => (
            <div key={d} className="contents">
              <span className="pr-1 text-right leading-5 text-slate-400">{d}</span>
              {p.grid[di].map((n, h) => (
                <span key={h} title={`${d} ${hh(h)}:00–${hh((h + 1) % 24)}:00: ${n}`} className={`h-5 rounded-sm ${STEPS[step(n, max)]}`} />
              ))}
              <span className="pl-1 font-mono leading-5 text-slate-400">{p.by_day[di] || ''}</span>
            </div>
          ))}
        </div>
      </div>
      <figcaption className="mt-1 flex items-center gap-1 text-[11px] text-slate-500">
        Fewer {STEPS.map((s, i) => <span key={i} className={`inline-block h-3 w-3 rounded-sm ${s}`} aria-hidden="true" />)} more · local time (UTC{TZ >= 0 ? '+' : '−'}{hh(Math.floor(Math.abs(TZ) / 60))}:{hh(Math.abs(TZ) % 60)})
      </figcaption>
    </figure>
  )
}

/** Pattern of life for a case's chronology (optionally one actor), or for one actor across cases. */
export function PatternOfLifeCard({ investigationId, actorName, tick = 0 }: { investigationId?: string; actorName?: string; tick?: number }) {
  const [actor, setActor] = useState('')
  const loaded = useLoad(() => (investigationId ? api.arguments.casePattern(investigationId, TZ, actor || undefined) : api.arguments.actorPattern(actorName ?? '', TZ)),
    [investigationId, actorName, actor, tick])
  const p = loaded.data && Array.isArray(loaded.data.grid) ? loaded.data : null
  return (
    <Card>
      <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-200">Pattern of life</h3>
          {p?.scope === 'actor' && <p className="text-xs text-slate-400">{p.actor} across {p.cases ?? 0} case{p.cases === 1 ? '' : 's'}</p>}
        </div>
        {investigationId && (p?.actors.length ?? 0) > 0 && (
          <label className="text-xs text-slate-300">Actor
            <select className={`${inputClass} mt-1`} value={actor} onChange={(e) => setActor(e.target.value)}>
              <option value="">Everyone on this case</option>{p!.actors.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
        )}
      </div>
      <LoadState loading={loaded.loading && !p} error={loaded.error}>
        {p && (p.total === 0 ? <p className="text-sm text-slate-300">No chronology entries{p.actor ? ` for ${p.actor}` : ''} yet.</p> : (
          <>
            <Grid p={p} />
            <ul className="mt-2 space-y-0.5 text-xs text-slate-300">
              {p.peak && <li>Busiest: <span className="font-semibold text-slate-100">{p.peak.day} {hh(p.peak.hour)}:00</span> ({p.peak.count} of {p.total}); busiest day {p.peak.busiest_day}, busiest hour {hh(p.peak.busiest_hour)}:00.</li>}
              {p.quiet && p.quiet.hours < 24 && <li>Quiet: nothing between {hh(p.quiet.from_hour)}:00 and {hh(p.quiet.to_hour)}:00 ({p.quiet.hours} hours).</li>}
            </ul>
            {p.off_pattern.length > 0 && (
              <div className="mt-2 rounded border border-status-warning/50 bg-status-warning/5 p-2 text-xs">
                <p className="font-semibold text-status-warning">Off pattern: at hours that are otherwise rare</p>
                <ul aria-label="Off-pattern entries" className="mt-1 space-y-0.5 text-slate-200">
                  {p.off_pattern.map((o) => <li key={o.id}>{o.day} {hh(o.hour)}:00 · {o.title}{p.scope === 'actor' ? ` (${o.investigation_title})` : ''} <span className="text-slate-500">{fmtTime(o.at).slice(0, 10)}</span></li>)}
                </ul>
              </div>
            )}
            <details className="mt-2 text-xs">
              <summary className="cursor-pointer text-accent-400">Counts as a table</summary>
              <div className="relative mt-1 overflow-x-auto">
                <table className="text-left font-mono text-[11px] text-slate-300">
                  <thead><tr><th className="pr-2">Day</th>{Array.from({ length: 24 }, (_, h) => <th key={h} className="px-1 font-normal text-slate-500">{hh(h)}</th>)}</tr></thead>
                  <tbody>{p.days.map((d, di) => <tr key={d}><th className="pr-2 font-normal text-slate-400">{d}</th>{p.grid[di].map((n, h) => <td key={h} className="px-1 text-center">{n || '·'}</td>)}</tr>)}</tbody>
                </table>
              </div>
            </details>
          </>
        ))}
      </LoadState>
    </Card>
  )
}
