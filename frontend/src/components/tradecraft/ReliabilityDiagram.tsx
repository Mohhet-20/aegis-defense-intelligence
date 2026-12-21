import { useState } from 'react'
import type { CalibrationBin } from '../../types/workspace'

const W = 320
const PAD = { l: 40, r: 12, t: 12, b: 36 }
const SIZE = W - PAD.l - PAD.r
const x = (v: number) => PAD.l + (v / 100) * SIZE
const y = (v: number) => PAD.t + SIZE - (v / 100) * SIZE

/** Stated probability (x) against how often it happened (y), one dot per decile sized by its count.
 *  On the dashed diagonal is perfect calibration; below it is overconfidence in "yes" calls. */
export function ReliabilityDiagram({ bins, label }: { bins: CalibrationBin[]; label: string }) {
  const [hover, setHover] = useState<CalibrationBin | null>(null)
  const [table, setTable] = useState(false)
  const points = bins.filter((b) => b.n > 0 && b.mean_probability !== null && b.observed !== null)
  const maxN = Math.max(1, ...points.map((b) => b.n))
  const summary = points.length === 0 ? 'No resolved judgments yet.'
    : points.map((b) => `${b.from}–${b.to}%: ${b.n} judged, ${b.observed}% happened`).join('; ')

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-200">Reliability diagram</h3>
        <button type="button" className="min-h-6 text-xs text-accent-400 hover:underline" aria-pressed={table} onClick={() => setTable((t) => !t)}>
          {table ? 'Show chart' : 'Show as table'}
        </button>
      </div>
      {table ? (
        <table className="w-full text-sm">
          <caption className="sr-only">{label}: stated probability against outcomes, by decile</caption>
          <thead><tr className="text-left text-xs text-slate-400"><th scope="col" className="py-1">Stated</th><th scope="col">Judgments</th><th scope="col">Mean stated</th><th scope="col">Happened</th></tr></thead>
          <tbody>
            {bins.map((b) => (
              <tr key={b.from} className="border-t border-charcoal-700 text-slate-200">
                <th scope="row" className="py-1 text-left font-normal">{b.from}–{b.to}%</th>
                <td>{b.n}</td><td>{b.mean_probability ?? '–'}{b.mean_probability !== null && '%'}</td><td>{b.observed ?? '–'}{b.observed !== null && '%'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="relative mx-auto max-w-sm">
          <svg viewBox={`0 0 ${W} ${W}`} role="img" aria-label={`${label}. ${summary}`} className="w-full">
            {[0, 25, 50, 75, 100].map((v) => (
              <g key={v}>
                <line x1={x(0)} x2={x(100)} y1={y(v)} y2={y(v)} className="stroke-charcoal-700" strokeWidth={1} />
                <text x={PAD.l - 6} y={y(v) + 4} textAnchor="end" className="fill-slate-400 text-[10px]">{v}%</text>
                <text x={x(v)} y={W - PAD.b + 14} textAnchor="middle" className="fill-slate-400 text-[10px]">{v}%</text>
              </g>
            ))}
            <line x1={x(0)} y1={y(0)} x2={x(100)} y2={y(100)} className="stroke-slate-500" strokeWidth={1.5} strokeDasharray="4 4" />
            <text x={x(62)} y={y(70)} className="fill-slate-400 text-[10px]" transform={`rotate(-45 ${x(62)} ${y(70)})`}>perfect calibration</text>
            <text x={x(50)} y={W - 4} textAnchor="middle" className="fill-slate-400 text-[10px]">Stated probability</text>
            <text x={10} y={y(50)} textAnchor="middle" className="fill-slate-400 text-[10px]" transform={`rotate(-90 10 ${y(50)})`}>Happened</text>
            {points.map((b) => {
              const r = 4 + 8 * Math.sqrt(b.n / maxN)
              return (
                <g key={b.from} onMouseEnter={() => setHover(b)} onMouseLeave={() => setHover(null)}>
                  <circle cx={x(b.mean_probability!)} cy={y(b.observed!)} r={r + 6} fill="transparent" />
                  <circle cx={x(b.mean_probability!)} cy={y(b.observed!)} r={r} className="fill-accent-500 stroke-charcoal-800" strokeWidth={2} />
                </g>
              )
            })}
          </svg>
          {hover && (
            <div role="tooltip" className="pointer-events-none absolute rounded-md border border-charcoal-600 bg-charcoal-900 px-2 py-1 text-xs text-slate-100 shadow-lg"
              style={{ left: `${(x(hover.mean_probability!) / W) * 100}%`, top: `${(y(hover.observed!) / W) * 100}%`, transform: 'translate(-50%, -130%)' }}>
              <div className="font-semibold">Stated {hover.from}–{hover.to}%</div>
              <div>{hover.n} judgment{hover.n === 1 ? '' : 's'}, mean {hover.mean_probability}%</div>
              <div>{hover.observed}% happened</div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
