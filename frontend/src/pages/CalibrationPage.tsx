import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { useLoad } from '../components/investigations/useLoad'
import { ReliabilityDiagram } from '../components/tradecraft/ReliabilityDiagram'
import { brierWords, overconfidenceWords } from '../components/tradecraft/tradecraftDisplay'
import { Card, PageHeader } from '../components/ui/Primitives'
import type { CalibrationReport, CalibrationScore } from '../types/workspace'

function Tile({ label, value, hint, tone = 'text-slate-100' }: { label: string; value: string; hint: string; tone?: string }) {
  return (
    <div className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3">
      <div className="text-xs text-slate-400">{label}</div>
      <div className={`font-mono text-2xl font-semibold ${tone}`}>{value}</div>
      <div className="text-xs text-slate-300">{hint}</div>
    </div>
  )
}

function Scores({ s, min }: { s: CalibrationScore; min: number }) {
  const over = s.overconfidence
  return (
    <>
      {!s.reliable && s.n > 0 && <p className="mb-3 text-xs text-status-warning">Only {s.n} resolved judgment{s.n === 1 ? '' : 's'}: read these as indicative until there are {min}.</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Calibration scores">
        <Tile label="Brier score (0 is perfect)" value={s.brier === null ? '–' : s.brier.toFixed(3)} hint={brierWords(s.brier)}
          tone={s.brier === null ? 'text-slate-100' : s.brier < 0.18 ? 'text-status-good' : s.brier < 0.25 ? 'text-status-warning' : 'text-status-critical'} />
        <Tile label="Skill vs. the base rate" value={s.skill === null ? '–' : `${s.skill > 0 ? '+' : ''}${Math.round(s.skill * 100)}%`}
          hint={s.skill === null ? 'Needs outcomes of both kinds' : s.skill > 0 ? 'Beats always forecasting the base rate' : 'No better than the base rate'} />
        <Tile label="Over- / underconfidence" value={over === null ? '–' : `${over > 0 ? '+' : ''}${over} pts`} hint={overconfidenceWords(over)}
          tone={over !== null && Math.abs(over) >= 5 ? 'text-status-warning' : 'text-slate-100'} />
        <Tile label="Resolved judgments" value={String(s.n)} hint={s.base_rate === null ? 'None yet' : `${s.base_rate}% of them happened`} />
      </div>
    </>
  )
}

function Report({ data }: { data: CalibrationReport }) {
  const [who, setWho] = useState<'organization' | 'mine'>('organization')
  const s = data[who]
  return (
    <div className="space-y-4">
      <div role="radiogroup" aria-label="Whose judgments" className="inline-flex rounded-md border border-charcoal-600 p-0.5">
        {(['organization', 'mine'] as const).map((k) => (
          <button key={k} type="button" role="radio" aria-checked={who === k} onClick={() => setWho(k)}
            className={`min-h-8 rounded px-3 text-sm ${who === k ? 'bg-accent-500/20 text-slate-100' : 'text-slate-300 hover:text-slate-100'}`}>
            {k === 'organization' ? 'Everyone' : 'Mine'}
          </button>
        ))}
      </div>
      <Scores s={s} min={data.min_reliable} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card><ReliabilityDiagram bins={s.bins} label={who === 'organization' ? 'Everyone' : 'My judgments'} /></Card>
        <Card>
          <h3 className="mb-2 text-sm font-semibold text-slate-200">Does confidence mean anything?</h3>
          <p className="mb-3 text-xs text-slate-400">Brier score by the confidence the analyst stated. High-confidence judgments should score best.</p>
          <ul className="space-y-2" aria-label="Brier score by confidence">
            {data.by_confidence.map((c) => (
              <li key={c.confidence} className="flex items-center gap-3 text-sm">
                <span className="w-24 capitalize text-slate-200">{c.confidence}</span>
                <span className="relative h-2 flex-1 rounded-full bg-charcoal-700" aria-hidden="true">
                  {c.brier !== null && <span className="absolute inset-y-0 left-0 rounded-full bg-accent-500" style={{ width: `${Math.min(100, (c.brier / 0.5) * 100)}%` }} />}
                </span>
                <span className="w-40 text-right text-xs text-slate-300">{c.brier === null ? 'no outcomes' : `Brier ${c.brier.toFixed(3)} · ${c.n} judged`}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-400">Shorter bars are better. {data.open} judgment{data.open === 1 ? '' : 's'} still open.</p>
        </Card>
      </div>
      <Card>
        <h3 className="mb-2 text-sm font-semibold text-slate-200">By analyst</h3>
        {data.people.length === 0 ? <p className="text-sm text-slate-400">Nobody has a resolved judgment yet.</p> : (
          <div className="relative overflow-x-auto" role="region" aria-label="Calibration by analyst" tabIndex={0}>
            <table className="w-full text-sm">
              <caption className="sr-only">Calibration by analyst, best Brier score first</caption>
              <thead><tr className="text-left text-xs text-slate-400"><th scope="col" className="py-1 pr-3">Analyst</th><th scope="col" className="pr-3">Resolved</th><th scope="col" className="pr-3">Brier</th><th scope="col" className="pr-3">Skill</th><th scope="col">Over/under</th></tr></thead>
              <tbody>
                {data.people.map((p) => (
                  <tr key={p.user_id ?? p.name} className="border-t border-charcoal-700 text-slate-200">
                    <th scope="row" className="py-1.5 pr-3 text-left font-normal">{p.name}{!p.reliable && <span className="ml-1 text-xs text-slate-400">(few)</span>}</th>
                    <td className="pr-3 font-mono">{p.n}</td>
                    <td className="pr-3 font-mono">{p.brier?.toFixed(3) ?? '–'}</td>
                    <td className="pr-3 font-mono">{p.skill === null ? '–' : `${Math.round(p.skill * 100)}%`}</td>
                    <td className="text-xs">{overconfidenceWords(p.overconfidence)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}

/** How good our probabilities are: Brier score, skill and over/underconfidence over resolved key judgments,
 *  and the judgments whose outcome should now be known. */
export function CalibrationPage() {
  const { user } = useAuth()
  const allowed = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const report = useLoad(() => (allowed ? api.tradecraft.calibration() : Promise.resolve(null)), [allowed])
  const awaiting = useLoad(() => (allowed ? api.tradecraft.awaiting() : Promise.resolve([])), [allowed])
  const due = Array.isArray(awaiting.data) ? awaiting.data : []
  return (
    <div>
      <PageHeader title="Calibration" description="Key judgments are scored once their outcome is known. A well-calibrated team's 70% calls happen about 70% of the time." />
      {!allowed ? <Card><p className="text-sm text-slate-300">Calibration is for people who make key judgments on investigations.</p></Card> : (
        <div className="space-y-4">
          {due.length > 0 && (
            <Card>
              <h2 className="mb-2 text-sm font-semibold text-slate-200">Outcome due ({due.length})</h2>
              <ul aria-label="Judgments waiting for an outcome" className="space-y-1 text-sm">
                {due.map((j) => (
                  <li key={j.id} className="flex flex-wrap gap-x-2">
                    <Link to={`/investigations/${j.investigation_id}?tab=analysis`} className="text-accent-400 hover:underline">{j.investigation_title}</Link>
                    <span className="text-slate-200">{j.statement}</span>
                    <span className="text-xs text-slate-400">{j.probability}% · due {j.resolve_by}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          <LoadState loading={report.loading && !report.data} error={report.error}>
            {report.data && <Report data={report.data} />}
          </LoadState>
        </div>
      )}
    </div>
  )
}
