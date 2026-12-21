import type { WarningLevel } from '../../types/workspace'
import { LEVELS, levelMeta } from './warningDisplay'

/** Four-step warning level meter; the level is also written out, so colour is never the only cue. */
export function LevelMeter({ level, percent }: { level: WarningLevel; percent: number }) {
  const at = LEVELS.findIndex((l) => l.key === level)
  const meta = levelMeta(level)
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className={`text-sm font-semibold ${meta.text}`}>{meta.label}</span>
        <span className="text-xs text-slate-400">{percent}% of weighted indicators seen</span>
      </div>
      <div className="mt-1 grid grid-cols-4 gap-0.5" aria-hidden="true">
        {LEVELS.map((l, i) => (
          <span key={l.key} className={`h-1.5 first:rounded-l-full last:rounded-r-full ${i <= at ? meta.bar : 'bg-charcoal-700'}`} />
        ))}
      </div>
    </div>
  )
}
