import { useState } from 'react'
import type { SourceTrackRecord } from '../../types/workspace'

/** Corroboration rate per month as bars (one series, so no legend); the 50% line marks "half held up". */
export function TrackRecordChart({ record }: { record: SourceTrackRecord }) {
  const [hover, setHover] = useState<number | null>(null)
  const pts = record.trend
  if (pts.length === 0) return <p className="text-sm text-slate-400">No graded reporting yet.</p>
  const W = 480, H = 160, L = 36, B = 24, T = 10
  const slot = (W - L - 8) / pts.length
  const bw = Math.max(8, Math.min(36, slot - 6))
  const y = (v: number) => T + (H - T - B) * (1 - v / 100)
  const summary = pts.map((p) => `${p.month}: ${p.rate}% of ${p.graded}`).join('; ')
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Corroboration rate by month. ${summary}`} className="w-full">
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={L} x2={W - 8} y1={y(v)} y2={y(v)} className={v === 50 ? 'stroke-slate-500' : 'stroke-charcoal-700'} strokeDasharray={v === 50 ? '4 4' : undefined} />
            <text x={L - 6} y={y(v) + 3} textAnchor="end" className="fill-slate-400 text-[10px]">{v}%</text>
          </g>
        ))}
        {pts.map((p, i) => {
          const cx = L + slot * i + slot / 2
          const top = y(p.rate)
          const h = Math.max(2, y(0) - top)
          return (
            <g key={p.month} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={cx - slot / 2} y={T} width={slot} height={H - T - B} fill="transparent" />
              <path d={`M${cx - bw / 2},${y(0)} v${-(h - 4)} q0,-4 4,-4 h${bw - 8} q4,0 4,4 v${h - 4} z`} className={hover === i ? 'fill-accent-400' : 'fill-accent-500'} />
              <text x={cx} y={H - 8} textAnchor="middle" className="fill-slate-400 text-[10px]">{p.month.slice(2)}</text>
            </g>
          )
        })}
      </svg>
      {hover !== null && (
        <div role="tooltip" className="pointer-events-none absolute rounded-md border border-charcoal-600 bg-charcoal-900 px-2 py-1 text-xs text-slate-100 shadow-lg"
          style={{ left: `${((L + slot * hover + slot / 2) / W) * 100}%`, top: 0, transform: 'translateX(-50%)' }}>
          <div className="font-semibold">{pts[hover].month}</div>
          <div>{pts[hover].corroborated} of {pts[hover].graded} corroborated ({pts[hover].rate}%)</div>
        </div>
      )}
    </div>
  )
}
