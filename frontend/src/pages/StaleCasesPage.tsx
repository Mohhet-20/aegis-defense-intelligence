import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { LoadState } from '../components/investigations/InvestigationBits'
import { fmtTime, useLoad } from '../components/investigations/useLoad'
import { HealthRing } from '../components/continuity/HealthRing'
import { GRADE_LABEL, gradeTone } from '../components/continuity/healthDisplay'
import { Card, PageHeader, StatusPill } from '../components/ui/Primitives'

const THRESHOLDS = [7, 14, 30, 60]
const BUCKETS = [
  { key: '14_29', label: '14–29 days' },
  { key: '30_59', label: '30–59 days' },
  { key: '60_plus', label: '60 days or more' },
] as const

/** Cases still in progress where nothing has happened for a while, longest idle first. */
export function StaleCasesPage() {
  const [params, setParams] = useSearchParams()
  const requested = Number(params.get('days'))
  const days = THRESHOLDS.includes(requested) ? requested : 14
  const mine = params.get('mine') === '1'
  const set = (next: { days?: number; mine?: boolean }) => {
    const p = new URLSearchParams()
    const d = next.days ?? days
    if (d !== 14) p.set('days', String(d))
    if (next.mine ?? mine) p.set('mine', '1')
    setParams(p, { replace: true })
  }
  const report = useLoad(() => api.continuity.stale(days, mine), [days, mine])
  const r = report.data
  const maxIdle = Math.max(1, ...(r?.items ?? []).map((i) => i.idle_days))

  return (
    <div>
      <PageHeader
        title="Stale cases"
        description="Investigations still in progress with no notes, tasks, links, analysis or status changes for a while. Closed and archived cases are left out."
      />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm text-slate-300">
            Idle for at least
            <select className="rounded-md border border-charcoal-600 bg-charcoal-900 px-2 py-1 text-sm text-slate-200" value={days} onChange={(e) => set({ days: Number(e.target.value) })}>
              {THRESHOLDS.map((d) => <option key={d} value={d}>{d} days</option>)}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={mine} onChange={(e) => set({ mine: e.target.checked })} /> Only cases assigned to me
          </label>
        </div>
      </Card>
      <LoadState loading={report.loading && !r} error={report.error}>
        {r && (
          <>
            <div className="mb-4 grid gap-3 sm:grid-cols-4" aria-label="Stale case summary">
              <div className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3">
                <div className="text-xs text-slate-400">Stale</div>
                <div className="text-2xl font-semibold text-slate-100">{r.total}</div>
                <div className="text-xs text-slate-400">of {r.in_progress} in progress</div>
              </div>
              {BUCKETS.map((b) => (
                <div key={b.key} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3">
                  <div className="text-xs text-slate-400">Idle {b.label}</div>
                  <div className="text-2xl font-semibold text-slate-100">{r.buckets[b.key]}</div>
                </div>
              ))}
            </div>
            {r.items.length === 0 ? (
              <Card><p className="text-sm text-slate-300">Nothing has been idle for {days} days or more. Every case in progress has moved recently.</p></Card>
            ) : (
              <ul aria-label="Stale cases" className="space-y-2">
                {r.items.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3">
                    <HealthRing score={i.health_score} grade={i.health_grade} size={40} />
                    <div className="min-w-[12rem] flex-1">
                      <Link to={`/investigations/${i.id}`} className="font-medium text-accent-400 hover:underline">{i.title}</Link>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                        <StatusPill status={i.priority} />
                        <span>{i.assignee_name ? `Owner: ${i.assignee_name}` : 'No owner'}</span>
                        {i.due_date && <span>Due {i.due_date}</span>}
                        {i.health_grade && <span className={gradeTone(i.health_grade).text}>Health {i.health_score} · {GRADE_LABEL[i.health_grade]}</span>}
                      </div>
                    </div>
                    <div className="w-full sm:w-56">
                      <div className="flex items-baseline justify-between text-xs">
                        <span className="font-semibold text-slate-100">Idle {i.idle_days} days</span>
                        <span className="text-slate-400">{i.last_activity_at ? fmtTime(i.last_activity_at).slice(0, 10) : ''}</span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-charcoal-700" aria-hidden="true">
                        <div className={`h-1.5 rounded-full ${i.idle_days >= 60 ? 'bg-status-critical' : i.idle_days >= 30 ? 'bg-status-serious' : 'bg-status-warning'}`}
                          style={{ width: `${Math.max(4, Math.round((i.idle_days / maxIdle) * 100))}%` }} />
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </LoadState>
    </div>
  )
}
