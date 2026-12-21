import { useState } from 'react'
import { api } from '../../api/client'
import type { AchMatrix, WorkspaceInvestigation } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { useLoad } from '../investigations/useLoad'
import { AchMatrixCard } from './AchMatrixCard'
import { AssumptionsCard } from './AssumptionsCard'
import { ChallengesCard } from './ChallengesCard'
import { WordingCheckCard } from './WordingCheckCard'
import { JudgmentsCard } from '../tradecraft/JudgmentsCard'
import { TradecraftReviewCard } from '../sources/TradecraftReviewCard'
import { DeceptionCheckCard } from '../products/DeceptionCheckCard'
import { ArgumentMapCard } from '../argument/ArgumentMapCard'

/** Structured analytic techniques for one investigation: competing hypotheses, key assumptions,
 *  devil's-advocate challenges and the wording check. */
export function AnalysisTab({ inv, canWrite }: { inv: WorkspaceInvestigation; canWrite: boolean }) {
  const loaded = useLoad(() => api.analysis.matrix(inv.id), [inv.id])
  const evidence = useLoad(() => api.workspace.evidence(inv.id), [inv.id])
  // Every change returns the whole recomputed matrix; keep the newest.
  const [latest, setLatest] = useState<AchMatrix | null>(null)
  const matrix = latest ?? loaded.data
  const editable = canWrite && inv.status !== 'archived'

  return (
    <div className="space-y-4">
      <LoadState loading={loaded.loading && !matrix} error={loaded.error}>
        {matrix && (
          <AchMatrixCard investigationId={inv.id} matrix={matrix} evidence={evidence.data ?? []} editable={editable} onMatrix={setLatest} />
        )}
      </LoadState>
      <div className="grid gap-4 xl:grid-cols-2">
        <AssumptionsCard investigationId={inv.id} hypotheses={matrix?.hypotheses ?? []} editable={editable} />
        <ChallengesCard investigationId={inv.id} ownerId={inv.assigned_user_id ?? null} hypotheses={matrix?.hypotheses ?? []} editable={editable} />
      </div>
      <ArgumentMapCard investigationId={inv.id} editable={editable} />
      <JudgmentsCard investigationId={inv.id} editable={editable} />
      <DeceptionCheckCard investigationId={inv.id} editable={editable} />
      <WordingCheckCard initialText={inv.description ?? ''} />
      <TradecraftReviewCard investigationId={inv.id} editable={editable} />
    </div>
  )
}
