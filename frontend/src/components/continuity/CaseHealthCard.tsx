import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card } from '../ui/Primitives'
import { LoadState } from '../investigations/InvestigationBits'
import { fmtTime, useLoad } from '../investigations/useLoad'
import { GRADE_LABEL, caseTabLink, gradeTone, idleText } from './healthDisplay'
import { HealthRing } from './HealthRing'

const TAB_LABEL: Record<string, string> = { overview: 'Overview', analysis: 'Analysis', notes: 'Notes & review', evidence: 'Evidence' }

/** Case health: a score out of 100 with every deduction explained and a link to where it is fixed. */
export function CaseHealthCard({ investigationId, refreshKey }: { investigationId: string; refreshKey?: unknown }) {
  const health = useLoad(() => api.continuity.health(investigationId), [investigationId, refreshKey])
  const h = health.data
  return (
    <Card>
      <LoadState loading={health.loading && !h} error={health.error}>
        {h && (
          <div className="flex flex-wrap items-start gap-4">
            <HealthRing score={h.score} grade={h.grade} />
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-semibold text-slate-200">Case health</h2>
              {h.score == null ? (
                <p className="text-sm text-slate-400">Not scored: the case is closed or archived.</p>
              ) : (
                <p className="text-sm">
                  <span className={`font-semibold ${gradeTone(h.grade).text}`}>{h.grade ? GRADE_LABEL[h.grade] : ''}</span>
                  <span className="text-slate-300"> · {h.score} out of 100</span>
                </p>
              )}
              <p className="text-xs text-slate-400">{idleText(h.idle_days)}{h.last_activity_at ? ` · last activity ${fmtTime(h.last_activity_at)}` : ''}</p>
              {h.factors.length > 0 && (
                <ul aria-label="What lowers the score" className="mt-2 space-y-1">
                  {h.factors.map((f) => (
                    <li key={f.key} className="flex flex-wrap items-baseline gap-x-2 text-sm">
                      <span className="w-9 shrink-0 text-right font-mono text-xs text-status-critical">{f.impact}</span>
                      <span className="font-medium text-slate-200">{f.label}</span>
                      <span className="text-slate-400">{f.detail}</span>
                      <Link to={caseTabLink(investigationId, f.tab)} aria-label={`Open ${TAB_LABEL[f.tab] ?? f.tab} to fix: ${f.label}`} className="min-h-6 py-1 text-xs text-accent-400 hover:underline">
                        Open {TAB_LABEL[f.tab] ?? f.tab}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
              {h.score === 100 && <p className="mt-1 text-xs text-slate-400">Nothing is holding this case back.</p>}
            </div>
          </div>
        )}
      </LoadState>
    </Card>
  )
}
