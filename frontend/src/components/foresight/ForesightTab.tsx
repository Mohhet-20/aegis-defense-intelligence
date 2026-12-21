import { PremortemCard } from './PremortemCard'
import { ScenarioMatrixCard } from './ScenarioMatrixCard'

/** Looking ahead on a case: how the assessment could fail, and which future is unfolding. */
export function ForesightTab({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  return (
    <div className="space-y-4">
      <ScenarioMatrixCard investigationId={investigationId} editable={editable} />
      <PremortemCard investigationId={investigationId} editable={editable} />
    </div>
  )
}
