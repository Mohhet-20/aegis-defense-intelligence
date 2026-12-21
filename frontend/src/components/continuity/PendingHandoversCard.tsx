import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { PendingHandover } from '../../types/workspace'
import { Card } from '../ui/Primitives'
import { fmtTime } from '../investigations/useLoad'

/** Cases handed to the signed-in person that they have not acknowledged yet. Shows nothing when none. */
export function PendingHandoversCard() {
  const [items, setItems] = useState<PendingHandover[]>([])
  useEffect(() => {
    api.continuity.pendingHandovers().then((r) => setItems(Array.isArray(r) ? r : []), () => setItems([]))
  }, [])
  if (items.length === 0) return null
  return (
    <Card className="mb-4 border-status-warning/60">
      <h2 className="mb-2 text-sm font-semibold text-slate-200">Handed over to you <span className="font-normal text-slate-400">({items.length})</span></h2>
      <ul aria-label="Handed over to you" className="divide-y divide-charcoal-700">
        {items.map((h) => (
          <li key={h.id} className="py-2">
            <Link to={`/investigations/${h.investigation_id}?tab=continuity`} className="font-medium text-accent-400 hover:underline">{h.investigation_title}</Link>
            <p className="mt-0.5 line-clamp-2 text-sm text-slate-300">{h.summary}</p>
            <p className="text-xs text-slate-400">From {h.from_name ?? 'a colleague'} · {fmtTime(h.created_at)} · read the brief and acknowledge it</p>
          </li>
        ))}
      </ul>
    </Card>
  )
}
