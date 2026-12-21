import { useId, useState } from 'react'
import { fmtCount, niceMax } from './chartFormat'

// Chart marks use accent-500 (dark #3b82f6, light #1d4ed8; theme variable): validated on the card surface (#16191f) for
// the dark lightness band, chroma floor and >= 3:1 contrast. Text stays in the text
// inks; the gridlines are hairlines one step off the surface.

export interface DayCount {
  date: string // YYYY-MM-DD, UTC
  count: number
}

const dayLabel = (iso: string, opts: Intl.DateTimeFormatOptions) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { timeZone: 'UTC', ...opts })

/**
 * Daily counts as columns. Hover or arrow keys (after focusing the chart) show
 * one day's value; the table under "Show as table" carries every value, so the
 * readout enhances and never gates.
 */
export function DailyColumns({ days, label }: { days: DayCount[]; label: string }) {
  const [active, setActive] = useState<number | null>(null)
  const tableId = useId()
  const max = niceMax(Math.max(0, ...days.map((d) => d.count)))
  const peak = days.reduce((best, d, i) => (d.count > days[best].count ? i : best), 0)
  const total = days.reduce((s, d) => s + d.count, 0)
  const last = days.length - 1
  // Counts are whole numbers: only add a middle tick when it is one.
  const ticks = max % 2 === 0 ? [0, max / 2, max] : [0, max]
  const shown = active ?? null

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!days.length) return
    const at = active ?? last
    const next = e.key === 'ArrowLeft' ? Math.max(0, at - 1) : e.key === 'ArrowRight' ? Math.min(last, at + 1) : e.key === 'Home' ? 0 : e.key === 'End' ? last : null
    if (next === null) return
    e.preventDefault()
    setActive(next)
  }

  const summary = `${label}: ${fmtCount(total)} in total, peak ${fmtCount(days[peak]?.count ?? 0)} on ${days[peak] ? dayLabel(days[peak].date, { month: 'short', day: 'numeric' }) : 'none'}.`

  return (
    <figure className="m-0">
      <div
        role="img"
        tabIndex={0}
        aria-label={`${summary} Use the left and right arrow keys to read each day.`}
        aria-describedby={tableId}
        onKeyDown={onKeyDown}
        onFocus={() => setActive((a) => a ?? last)}
        onBlur={() => setActive(null)}
        onPointerLeave={() => setActive(null)}
        className="relative rounded-md pl-9 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-accent-500"
      >
        {/* Gridlines with y ticks: hairline, solid, recessive. */}
        <div className="pointer-events-none absolute inset-y-0 left-0 right-0 h-40" aria-hidden="true">
          {ticks.map((t) => (
            <div key={t} className="absolute left-0 right-0 flex items-center" style={{ bottom: `${(t / max) * 100}%`, transform: 'translateY(50%)' }}>
              <span className="w-8 pr-1.5 text-right text-[11px] tabular-nums text-slate-500">{fmtCount(t)}</span>
              <span className={`h-px flex-1 ${t === 0 ? 'bg-slate-600' : 'bg-charcoal-700'}`} />
            </div>
          ))}
        </div>

        <div className="relative flex h-40 items-end gap-0.5" aria-hidden="true">
          {days.map((d, i) => {
            const h = (d.count / max) * 100
            const labelled = d.count > 0 && (i === peak || i === last)
            return (
              <div key={d.date} className="relative flex h-full flex-1 items-end justify-center" onPointerEnter={() => setActive(i)}>
                {labelled && shown === null && (
                  <span className="absolute text-[11px] font-medium tabular-nums text-slate-200" style={{ bottom: `calc(${h}% + 4px)` }}>
                    {fmtCount(d.count)}
                  </span>
                )}
                <div
                  className={`w-full max-w-6 rounded-t-[4px] transition-[filter] ${shown === i ? 'brightness-125' : ''}`}
                  style={{ height: d.count ? `max(${h}%, 2px)` : 0, background: 'var(--color-accent-500)' }}
                />
                {shown === i && (
                  <div
                    className="absolute z-10 whitespace-nowrap rounded-md border border-charcoal-600 bg-charcoal-900 px-2.5 py-1.5 text-xs shadow-lg"
                    style={{ bottom: `calc(${h}% + 8px)`, ...(i > last / 2 ? { right: 0 } : { left: 0 }) }}
                  >
                    <div className="text-sm font-semibold tabular-nums text-slate-100">{fmtCount(d.count)}</div>
                    <div className="text-slate-400">{dayLabel(d.date, { weekday: 'short', month: 'short', day: 'numeric' })}</div>
                  </div>
                )}
              </div>
            )
          })}
        </div>

        <div className="mt-1.5 flex gap-0.5 text-[11px] text-slate-500" aria-hidden="true">
          {days.map((d, i) => (
            <span
              key={d.date}
              className={`relative flex-1 whitespace-nowrap tabular-nums ${i === 0 ? 'text-left' : i === last ? 'text-right' : 'text-center'}`}
            >
              {i === 0 || i === last || i === Math.floor(last / 2) ? dayLabel(d.date, { month: 'short', day: 'numeric' }) : ''}
            </span>
          ))}
        </div>
      </div>
      <p className="sr-only" aria-live="polite">
        {shown !== null && days[shown] ? `${dayLabel(days[shown].date, { weekday: 'long', month: 'long', day: 'numeric' })}: ${fmtCount(days[shown].count)}` : ''}
      </p>
      <details className="mt-3 text-xs text-slate-400">
        <summary className="cursor-pointer select-none hover:text-slate-200">Show as table</summary>
        <table id={tableId} className="mt-2 w-full max-w-sm text-left">
          <caption className="sr-only">{label}</caption>
          <thead>
            <tr className="text-slate-500">
              <th scope="col" className="py-1 font-medium">Day (UTC)</th>
              <th scope="col" className="py-1 text-right font-medium">Events</th>
            </tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.date} className="border-t border-charcoal-700">
                <td className="py-1">{dayLabel(d.date, { weekday: 'short', month: 'short', day: 'numeric' })}</td>
                <td className="py-1 text-right tabular-nums text-slate-200">{d.count.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}

export interface CategoryCount {
  key: string
  label: string
  count: number
}

/**
 * Magnitude by category as horizontal bars in one hue, in a fixed order (never
 * re-sorted by value, so a category keeps its row). Every bar carries its value
 * at the tip (its share is in the accessible name), so nothing hides behind hover.
 */
export function CategoryBars({ rows, label }: { rows: CategoryCount[]; label: string }) {
  const total = rows.reduce((s, r) => s + r.count, 0)
  const max = Math.max(1, ...rows.map((r) => r.count))
  return (
    <figure className="m-0">
      <figcaption className="sr-only">{label}</figcaption>
      <ul className="space-y-2.5">
        {rows.map((r) => {
          const share = total ? Math.round((r.count / total) * 100) : 0
          return (
            <li key={r.key} className="grid grid-cols-[5.5rem_1fr] items-center gap-3 text-xs" aria-label={`${r.label}: ${r.count.toLocaleString()} (${share}%)`}>
              <span className="truncate text-slate-300" aria-hidden="true">{r.label}</span>
              <span className="flex items-center gap-2" aria-hidden="true">
                <span className="h-3 rounded-r-[4px]" style={{ width: r.count ? `max(${(r.count / max) * 82}%, 3px)` : 0, background: 'var(--color-accent-500)' }} />
                <span className="tabular-nums text-slate-200">{fmtCount(r.count)}</span>
              </span>
            </li>
          )
        })}
      </ul>
    </figure>
  )
}
