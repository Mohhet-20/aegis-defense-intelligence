import { api } from '../../api/client'
import type { ChainNode } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { useLoad } from '../investigations/useLoad'
import { Card } from '../ui/Primitives'

function NodeName({ n }: { n: ChainNode }) {
  return (
    <span className={n.in_case ? 'text-slate-100' : 'text-slate-300 italic'}>
      {n.title}{!n.in_case && <span className="not-italic text-[11px] text-slate-500"> (not on this case)</span>}
      {n.credibility && <span className="ml-1 rounded border border-charcoal-600 px-1 font-mono text-[11px] not-italic text-slate-300" title="Information credibility">{n.credibility}</span>}
    </span>
  )
}

/** How many independent origins stand behind the case's evidence. Reports that trace to one origin are grouped;
 *  loops of reports citing each other, and "confirmed" grades with no independent confirmation, are flagged. */
export function ReportingChainsCard({ investigationId, tick = 0 }: { investigationId: string; tick?: number }) {
  const loaded = useLoad(() => api.chains.reporting(investigationId), [investigationId, tick])
  const d = loaded.data && Array.isArray(loaded.data.clusters) ? loaded.data : null
  const pct = d && d.apparent ? Math.round((100 * d.independent) / d.apparent) : 0
  const problems = d ? d.shared_clusters + d.cycles.length + d.false_confirmations.length : 0
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-200">Independent origins</h3>
        {d && d.apparent > 0 && <p className="text-xs text-slate-300"><span className="font-mono text-base font-semibold text-slate-100">{d.independent}</span> independent origin{d.independent === 1 ? '' : 's'} behind <span className="font-mono text-base font-semibold text-slate-100">{d.apparent}</span> report{d.apparent === 1 ? '' : 's'}</p>}
      </div>
      <LoadState loading={loaded.loading && !d} error={loaded.error}>
        {d && (d.apparent === 0 ? <p className="mt-1 text-sm text-slate-300">No evidence on this case yet.</p> : (
          <>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-charcoal-700" role="img" aria-label={`${pct}% of reports have their own origin`}>
              <div className={`h-full rounded-full ${pct < 60 ? 'bg-status-warning' : 'bg-status-good'}`} style={{ width: `${Math.max(pct, 3)}%` }} />
            </div>
            {problems === 0 && <p className="mt-2 text-xs text-slate-400">No shared origins recorded. Link reports that repeat or cite each other from each item's <em>Reporting chain</em> card.</p>}
            {d.false_confirmations.length > 0 && (
              <div role="alert" className="mt-3 rounded border border-status-critical/50 bg-status-critical/5 p-2 text-xs text-slate-200">
                <p className="font-semibold text-status-critical">Graded “confirmed by other sources”, but nothing independent confirms it:</p>
                <ul className="mt-1 list-disc pl-5">{d.false_confirmations.map((n) => <li key={n.id}>{n.title}</li>)}</ul>
              </div>
            )}
            {d.cycles.length > 0 && (
              <div className="mt-3 rounded border border-status-warning/50 bg-status-warning/5 p-2 text-xs text-slate-200">
                <p className="font-semibold text-status-warning">Circular reporting: these reports cite each other</p>
                <ul className="mt-1 space-y-0.5">{d.cycles.map((c, i) => <li key={i}>{c.map((n) => n.title).join(' ⇄ ')}</li>)}</ul>
              </div>
            )}
            {d.shared_clusters > 0 && (
              <ul aria-label="Shared origins" className="mt-3 space-y-3">
                {d.clusters.filter((c) => c.shared).map((c, i) => (
                  <li key={i} className="text-sm">
                    <p className="text-xs text-slate-400">{c.items.length} reports trace to {c.circular ? 'a reporting loop' : 'one origin'}:</p>
                    <p className="mt-0.5"><span className="mr-1 text-[11px] uppercase tracking-wide text-status-warning">Origin</span>{c.origin.map((n, k) => <span key={n.id}>{k > 0 && ' ⇄ '}<NodeName n={n} /></span>)}</p>
                    <ul className="ml-3 mt-1 space-y-0.5 border-l-2 border-status-warning/50 pl-3">
                      {c.items.map((n) => <li key={n.id}><NodeName n={n} /></li>)}
                    </ul>
                  </li>
                ))}
              </ul>
            )}
          </>
        ))}
      </LoadState>
    </Card>
  )
}
