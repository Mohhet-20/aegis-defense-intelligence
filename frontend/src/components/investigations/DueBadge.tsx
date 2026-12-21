import { dueInfo } from './dueDate'

const TONES = {
  overdue: 'border-status-critical/40 text-status-critical',
  soon: 'border-status-warning/40 text-status-warning',
  later: 'border-charcoal-600 text-slate-400',
  done: 'border-charcoal-600 text-slate-400',
}

/** Due date as words ("Overdue by 3 days"); colour only repeats what the text says. */
export function DueBadge({ due, status }: { due: string | null | undefined; status: string }) {
  const info = dueInfo(due, status)
  if (!info) return null
  return (
    <span title={due ?? undefined} className={`inline-block whitespace-nowrap rounded-sm border px-1.5 text-[11px] font-medium ${TONES[info.tone]}`}>
      {info.text}
    </span>
  )
}
