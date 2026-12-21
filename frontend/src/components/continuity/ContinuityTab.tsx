import { api } from '../../api/client'
import type { WorkspaceInvestigation } from '../../types/workspace'
import { useLoad } from '../investigations/useLoad'
import { DecisionLogCard } from './DecisionLogCard'
import { HandoverCard } from './HandoverCard'

/** Continuity: the handover brief and the decision log, so the case survives a change of hands. */
export function ContinuityTab({ inv, canWrite, onChanged }: { inv: WorkspaceInvestigation; canWrite: boolean; onChanged: () => void }) {
  const people = useLoad(() => api.workspace.mentionable(inv.id), [inv.id])
  const editable = canWrite && inv.status !== 'archived'
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <HandoverCard investigationId={inv.id} editable={editable} people={people.data ?? []} onChanged={onChanged} />
      <DecisionLogCard investigationId={inv.id} editable={editable} people={people.data ?? []} />
    </div>
  )
}
