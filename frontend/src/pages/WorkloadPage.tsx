import { Link } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { useLoad } from '../components/investigations/useLoad'
import { Card, PageHeader } from '../components/ui/Primitives'
import type { WorkloadRow } from '../types/workspace'

const PRIORITIES = [
  { key: 'urgent', label: 'Urgent', cls: 'bg-status-critical' },
  { key: 'high', label: 'High', cls: 'bg-status-serious' },
  { key: 'normal', label: 'Normal', cls: 'bg-accent-500' },
  { key: 'low', label: 'Low', cls: 'bg-slate-500' },
] as const

function PriorityBar({ row, max }: { row: WorkloadRow; max: number }) {
  const width = max > 0 ? (row.open_cases / max) * 100 : 0
  return (
    <div className="flex items-center gap-2">
      <span className="w-6 text-right font-mono text-sm font-semibold text-slate-100">{row.open_cases}</span>
      <div className="h-3 min-w-[6rem] flex-1" aria-hidden="true">
        <div className="flex h-3 gap-0.5" style={{ width: `${width}%` }}>
          {PRIORITIES.filter((p) => row.by_priority[p.key] > 0).map((p) => (
            <span key={p.key} title={`${p.label}: ${row.by_priority[p.key]}`} className={`h-3 first:rounded-l last:rounded-r ${p.cls}`} style={{ flexGrow: row.by_priority[p.key] }} />
          ))}
        </div>
      </div>
      <span className="sr-only">{PRIORITIES.map((p) => `${p.label} ${row.by_priority[p.key]}`).join(', ')}</span>
    </div>
  )
}

function Num({ value, warn }: { value: number; warn?: boolean }) {
  return <span className={`font-mono text-sm ${value === 0 ? 'text-slate-500' : warn ? 'font-semibold text-status-critical' : 'text-slate-200'}`}>{value}</span>
}

/** Who carries what: open cases by priority, deadlines, risk and tasks per person. */
export function WorkloadPage() {
  const { user } = useAuth()
  const isViewer = user?.role === 'viewer'
  // Viewers are refused by the server; do not ask.
  const report = useLoad(() => (isViewer ? Promise.resolve(null) : api.continuity.workload()), [isViewer])
  const r = report.data
  const forbidden = isViewer || (report.error instanceof ApiError && report.error.status === 403)
  const max = Math.max(1, ...(r ? [r.unassigned.open_cases, ...r.people.map((p) => p.open_cases)] : [1]))

  return (
    <div>
      <PageHeader
        title="Workload"
        description="Open cases and tasks per person, with what is overdue, due within a week, at risk or idle. Counts cover the cases you can open."
      />
      {forbidden ? (
        <Card><p className="text-sm text-slate-300">The workload view is for people who manage investigations.</p></Card>
      ) : (
        <LoadState loading={report.loading && !r} error={report.error}>
          {r && (
            <Card>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-slate-300">{r.totals.open_cases} open cases · {r.totals.open_tasks} open tasks · idle means {r.stale_days}+ days without activity</p>
                <ul aria-label="Priority colours" className="flex flex-wrap gap-3 text-xs text-slate-400">
                  {PRIORITIES.map((p) => <li key={p.key} className="flex items-center gap-1.5"><span aria-hidden="true" className={`h-2.5 w-2.5 rounded-sm ${p.cls}`} />{p.label}</li>)}
                </ul>
              </div>
              <div role="region" aria-label="Workload table" tabIndex={0} className="relative overflow-x-auto rounded-md border border-charcoal-700 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-accent-500">
                <table className="w-full min-w-[52rem] border-collapse text-left text-sm">
                  <caption className="sr-only">Open cases (by priority), overdue and due-soon cases, at-risk and idle cases, open and overdue tasks, and handovers waiting, per person</caption>
                  <thead>
                    <tr className="border-b border-charcoal-700 bg-charcoal-900/60 text-xs text-slate-400">
                      <th scope="col" className="px-3 py-2 font-medium">Person</th>
                      <th scope="col" className="w-[28%] px-3 py-2 font-medium">Open cases</th>
                      <th scope="col" className="px-2 py-2 font-medium">Overdue</th>
                      <th scope="col" className="px-2 py-2 font-medium">Due ≤ 7 days</th>
                      <th scope="col" className="px-2 py-2 font-medium">At risk</th>
                      <th scope="col" className="px-2 py-2 font-medium">Idle</th>
                      <th scope="col" className="px-2 py-2 font-medium">Open tasks</th>
                      <th scope="col" className="px-2 py-2 font-medium">Overdue tasks</th>
                      <th scope="col" className="px-2 py-2 font-medium">Handovers waiting</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.unassigned.open_cases > 0 && (
                      <tr className="border-b border-charcoal-700 bg-status-warning/5">
                        <th scope="row" className="px-3 py-2 font-medium text-status-warning">Unassigned</th>
                        <td className="px-3 py-2"><PriorityBar row={r.unassigned} max={max} /></td>
                        <td className="px-2 py-2"><Num value={r.unassigned.overdue_cases} warn /></td>
                        <td className="px-2 py-2"><Num value={r.unassigned.due_this_week} /></td>
                        <td className="px-2 py-2"><Num value={r.unassigned.at_risk_cases} warn /></td>
                        <td className="px-2 py-2"><Num value={r.unassigned.stale_cases} /></td>
                        <td className="px-2 py-2 text-slate-500">–</td>
                        <td className="px-2 py-2 text-slate-500">–</td>
                        <td className="px-2 py-2 text-slate-500">–</td>
                      </tr>
                    )}
                    {r.people.map((p) => (
                      <tr key={p.user_id} className="border-b border-charcoal-700/70">
                        <th scope="row" className="px-3 py-2 font-normal">
                          <div className="font-medium text-slate-200">{p.name}</div>
                          <div className="text-xs capitalize text-slate-400">{p.role}</div>
                        </th>
                        <td className="px-3 py-2"><PriorityBar row={p} max={max} /></td>
                        <td className="px-2 py-2"><Num value={p.overdue_cases} warn /></td>
                        <td className="px-2 py-2"><Num value={p.due_this_week} /></td>
                        <td className="px-2 py-2"><Num value={p.at_risk_cases} warn /></td>
                        <td className="px-2 py-2"><Num value={p.stale_cases} /></td>
                        <td className="px-2 py-2"><Num value={p.open_tasks} /></td>
                        <td className="px-2 py-2"><Num value={p.overdue_tasks} warn /></td>
                        <td className="px-2 py-2"><Num value={p.pending_handovers} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-3 text-xs text-slate-400">
                See idle cases on <Link to="/stale" className="text-accent-400 hover:underline">Stale cases</Link>, and deadlines on the <Link to="/calendar" className="text-accent-400 hover:underline">Calendar</Link>.
              </p>
            </Card>
          )}
        </LoadState>
      )}
    </div>
  )
}
