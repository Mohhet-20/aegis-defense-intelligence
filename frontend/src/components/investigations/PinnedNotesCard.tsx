import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card } from '../ui/Primitives'
import { fmtTime, useLoad } from './useLoad'

/** The case's pinned notes, on its Overview. Shown only when something is pinned. */
export function PinnedNotesCard({ investigationId }: { investigationId: string }) {
  const notes = useLoad(() => api.workspace.notes(investigationId), [investigationId])
  const pinned = (notes.data ?? []).filter((n) => n.pinned_at).sort((a, b) => (b.pinned_at ?? '').localeCompare(a.pinned_at ?? ''))
  if (pinned.length === 0) return null
  return (
    <Card>
      <h2 className="mb-3 flex items-baseline justify-between text-sm font-semibold text-slate-200">
        Pinned notes
        <Link to={`/investigations/${investigationId}?tab=notes`} className="text-xs font-normal text-accent-400 hover:underline">All notes</Link>
      </h2>
      <ul aria-label="Pinned notes" className="space-y-2">
        {pinned.map((n) => (
          <li key={n.id} className="rounded-md border border-accent-500/30 bg-accent-500/5 p-2 text-sm">
            <p className="whitespace-pre-wrap text-slate-200">{n.body}</p>
            <p className="mt-1 text-xs text-slate-400">{n.note_kind.replace('_', ' ')} · written {fmtTime(n.created_at)}</p>
          </li>
        ))}
      </ul>
    </Card>
  )
}
