import type { HealthGrade } from '../../types/workspace'
import { gradeTone, ringDash } from './healthDisplay'

/** A 0–100 ring with the score in the middle; decorative, so the caller states the score in text too. */
export function HealthRing({ score, grade, size = 64 }: { score: number | null; grade: HealthGrade | null; size?: number }) {
  const r = 26
  const tone = gradeTone(grade)
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="shrink-0">
      <circle cx="32" cy="32" r={r} fill="none" strokeWidth="6" className="stroke-charcoal-700" />
      <circle cx="32" cy="32" r={r} fill="none" strokeWidth="6" strokeLinecap="round" className={tone.stroke}
        strokeDasharray={ringDash(score, r)} transform="rotate(-90 32 32)" />
      <text x="32" y="37" textAnchor="middle" className="fill-slate-100 font-mono text-[15px] font-semibold">{score ?? '–'}</text>
    </svg>
  )
}
