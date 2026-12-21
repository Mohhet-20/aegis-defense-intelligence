import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { LoadState } from '../components/investigations/InvestigationBits'
import { useLoad } from '../components/investigations/useLoad'
import { monthGrid, monthLabel, shiftMonth, thisMonth, todayIso } from '../components/work/calendarDates'
import { Button, Card, PageHeader } from '../components/ui/Primitives'
import type { CalendarItem } from '../types/workspace'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const PRIORITY_DOT: Record<string, string> = {
  urgent: 'bg-status-critical', high: 'bg-status-serious', normal: 'bg-accent-500', low: 'bg-slate-500',
}

function Entry({ item }: { item: CalendarItem }) {
  return (
    <Link to={`/investigations/${item.investigation_id}`} className="group flex min-h-6 items-start gap-1.5 rounded px-1 py-1 text-xs hover:bg-charcoal-700/60">
      <span aria-hidden="true" className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${PRIORITY_DOT[item.priority] ?? 'bg-slate-500'}`} />
      <span className="min-w-0 text-slate-200 group-hover:underline">
        {item.type === 'task' ? <><span className="text-slate-400">Task: </span>{item.title}<span className="block truncate text-slate-400">in {item.investigation_title}</span></> : item.title}
        <span className="sr-only">, {item.priority} priority</span>
      </span>
    </Link>
  )
}

/** Due dates of open investigations and their open tasks, a month at a time. */
export function CalendarPage() {
  const [params, setParams] = useSearchParams()
  const requested = params.get('month') ?? ''
  const month = /^\d{4}-(0[1-9]|1[0-2])$/.test(requested) ? requested : thisMonth()
  const mine = params.get('mine') === '1'
  const set = (next: { month?: string; mine?: boolean }) => {
    const m = next.month ?? month
    const mi = next.mine ?? mine
    const p = new URLSearchParams()
    if (m !== thisMonth()) p.set('month', m)
    if (mi) p.set('mine', '1')
    setParams(p, { replace: true })
  }
  const { weeks, start, end } = monthGrid(month)
  const items = useLoad(() => api.workspace.calendar(start, end, mine), [start, end, mine])
  const byDay = new Map<string, CalendarItem[]>()
  for (const i of items.data ?? []) byDay.set(i.due_date, [...(byDay.get(i.due_date) ?? []), i])
  const today = todayIso()
  const days = [...byDay.keys()].sort()

  return (
    <div>
      <PageHeader
        title="Calendar"
        description="When open investigations and their open tasks are due. Closed and archived cases, and finished tasks, are left out."
      />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={() => set({ month: shiftMonth(month, -1) })} aria-label="Previous month">‹ Previous</Button>
          <h2 aria-live="polite" className="min-w-36 text-center text-base font-semibold text-slate-100">{monthLabel(month)}</h2>
          <Button variant="secondary" onClick={() => set({ month: shiftMonth(month, 1) })} aria-label="Next month">Next ›</Button>
          {month !== thisMonth() && <Button variant="secondary" onClick={() => set({ month: thisMonth() })}>This month</Button>}
          <label className="ml-auto flex items-center gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={mine} onChange={(e) => set({ mine: e.target.checked })} /> Only my cases and tasks
          </label>
        </div>
      </Card>

      <LoadState loading={items.loading && !items.data} error={items.error}>
        <table aria-label={`Due dates, ${monthLabel(month)}`} className="hidden w-full table-fixed border-collapse md:table">
          <thead>
            <tr>{WEEKDAYS.map((d) => <th key={d} scope="col" className="pb-1 text-left text-xs font-medium uppercase tracking-wide text-slate-400">{d}</th>)}</tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week[0].iso}>
                {week.map((d) => {
                  const entries = byDay.get(d.iso) ?? []
                  const past = d.iso < today
                  return (
                    <td key={d.iso} className={`h-28 border border-charcoal-700/60 p-1 align-top ${d.inMonth ? 'bg-charcoal-800/60' : 'bg-charcoal-900/40'}`}>
                      <div className={`mb-1 text-xs ${d.iso === today ? 'inline-block rounded-full bg-accent-600 px-1.5 font-semibold text-white' : d.inMonth ? 'text-slate-300' : 'text-slate-500'}`}>
                        {d.day}{d.iso === today && <>{' '}<span className="sr-only">(today)</span></>}
                      </div>
                      {entries.length > 0 && (
                        <ul aria-label={`Due ${d.iso}${past ? ', overdue' : ''}`} className={past ? 'border-l-2 border-status-critical/70 pl-0.5' : ''}>
                          {entries.map((i) => <li key={`${i.type}-${i.id}`}><Entry item={i} /></li>)}
                        </ul>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>

        <div className="md:hidden">
          {days.length === 0 ? <p className="text-sm text-slate-400">Nothing is due this month.</p> : (
            <ol aria-label={`Due dates, ${monthLabel(month)}`} className="space-y-3">
              {days.map((iso) => (
                <li key={iso}>
                  <h3 className={`mb-1 text-xs font-semibold ${iso < today ? 'text-status-critical' : 'text-slate-300'}`}>
                    {new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })}
                    {iso < today ? ' · overdue' : iso === today ? ' · today' : ''}
                  </h3>
                  <ul className="rounded-md border border-charcoal-700 p-1">{(byDay.get(iso) ?? []).map((i) => <li key={`${i.type}-${i.id}`}><Entry item={i} /></li>)}</ul>
                </li>
              ))}
            </ol>
          )}
        </div>
        {items.data && items.data.length === 0 && <p className="mt-3 hidden text-sm text-slate-400 md:block">Nothing is due this month.</p>}
      </LoadState>
    </div>
  )
}
