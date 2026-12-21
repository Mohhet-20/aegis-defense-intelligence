import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { useLoad } from '../investigations/useLoad'
import { Card } from '../ui/Primitives'
import { requirementStatusLabel } from './warningDisplay'

/** The intelligence requirements this case is helping to answer. Hidden when there are none. */
export function CaseRequirementsCard({ investigationId }: { investigationId: string }) {
  const reqs = useLoad(() => api.intel.caseRequirements(investigationId), [investigationId])
  const items = Array.isArray(reqs.data) ? reqs.data : []
  if (items.length === 0) return null
  return (
    <Card>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Answers requirements</h2>
        <Link to="/requirements" className="text-xs text-accent-400 hover:underline">All requirements</Link>
      </div>
      <ul aria-label="Requirements this case answers" className="space-y-2">
        {items.map((r) => (
          <li key={r.id} className="text-sm">
            <span className="mr-2 rounded bg-charcoal-700 px-1.5 py-0.5 font-mono text-xs text-slate-100">{r.code}</span>
            <span className="text-slate-200">{r.question}</span>
            <span className="ml-2 text-xs text-slate-400">P{r.priority} · {requirementStatusLabel(r.status)}{r.ltiov ? ` · until ${r.ltiov}` : ''}</span>
            {r.overdue && <span className="ml-2 text-xs font-semibold text-status-critical">Past its LTIOV</span>}
          </li>
        ))}
      </ul>
    </Card>
  )
}
