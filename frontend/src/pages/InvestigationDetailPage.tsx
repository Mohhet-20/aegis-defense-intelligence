import { useEffect } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { AnalysisTab } from '../components/analysis/AnalysisTab'
import { ContinuityTab } from '../components/continuity/ContinuityTab'
import { BriefingTab } from '../components/intel/BriefingTab'
import { ChronologyTab } from '../components/tradecraft/ChronologyTab'
import { ForesightTab } from '../components/foresight/ForesightTab'
import { CopilotTab } from '../components/investigations/CopilotTab'
import { EvidenceTab } from '../components/investigations/EvidenceTab'
import { FollowButton } from '../components/investigations/FollowButton'
import { NotesPanel } from '../components/investigations/NotesTab'
import { OverviewTab } from '../components/investigations/OverviewTab'
import { SearchTab } from '../components/investigations/SearchTab'
import { TimelineTab } from '../components/investigations/TimelineTab'
import { useLoad } from '../components/investigations/useLoad'
import { forgetCase, rememberCase } from '../components/work/recentCases'
import { ApiError } from '../api/client'
import { PageHeader, Tabs } from '../components/ui/Primitives'

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'evidence', label: 'Evidence' },
  { key: 'timeline', label: 'Timeline' },
  { key: 'chronology', label: 'Chronology' },
  { key: 'analysis', label: 'Analysis' },
  { key: 'foresight', label: 'Foresight' },
  { key: 'continuity', label: 'Handover & decisions' },
  { key: 'briefing', label: 'Briefing' },
  { key: 'notes', label: 'Notes & review' },
  { key: 'search', label: 'Search & relationships' },
  { key: 'copilot', label: 'Copilot' },
]

export function InvestigationDetailPage() {
  const { investigationId = '' } = useParams<{ investigationId: string }>()
  const { user } = useAuth()
  // The tab lives in the URL (?tab=notes) so a notification or a shared link opens it directly.
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab')
  const tab = TABS.some((t) => t.key === requested) ? (requested as string) : 'overview'
  const setTab = (key: string) => setParams(key === 'overview' ? {} : { tab: key }, { replace: true })
  const inv = useLoad(() => api.workspace.get(investigationId), [investigationId])
  const canManage = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const canVerify = canManage
  // Remember the case for My Work's "Recently viewed" (this browser only); drop it if it no longer opens.
  const title = inv.data?.id === investigationId ? inv.data.title : null
  useEffect(() => {
    if (title) rememberCase(user?.id, { id: investigationId, title })
  }, [user?.id, investigationId, title])
  const gone = inv.error instanceof ApiError && inv.error.status === 404
  useEffect(() => {
    if (gone) forgetCase(user?.id, investigationId)
  }, [gone, user?.id, investigationId])

  return (
    <div>
      <LoadState loading={inv.loading && !inv.data} error={inv.error}>
        {inv.data && (
          <>
            <PageHeader
              title={inv.data.title}
              description={<><Link to="/investigations" className="text-accent-400 hover:underline">Investigations</Link> / {inv.data.id}</>}
              actions={<FollowButton investigationId={inv.data.id} />}
            />
            <Tabs tabs={TABS} active={tab} onChange={setTab} />
            {tab === 'overview' && <OverviewTab inv={inv.data} canWrite={canManage} onChanged={inv.reload} />}
            {tab === 'evidence' && <EvidenceTab investigationId={inv.data.id} canWrite={canManage} canVerify={canVerify} readOnly={inv.data.status === 'archived'} />}
            {tab === 'timeline' && <TimelineTab investigationId={inv.data.id} />}
            {tab === 'chronology' && <ChronologyTab investigationId={inv.data.id} editable={canManage && inv.data.status !== 'archived'} />}
            {tab === 'foresight' && <ForesightTab investigationId={inv.data.id} editable={canManage && inv.data.status !== 'archived'} />}
            {tab === 'analysis' && <AnalysisTab inv={inv.data} canWrite={canManage} />}
            {tab === 'continuity' && <ContinuityTab inv={inv.data} canWrite={canManage} onChanged={inv.reload} />}
            {tab === 'briefing' && <BriefingTab investigationId={inv.data.id} canExport={canManage} />}
            {tab === 'notes' && <NotesPanel investigationId={inv.data.id} canWrite={canManage} readOnly={inv.data.status === 'archived'} />}
            {tab === 'search' && <SearchTab investigationId={inv.data.id} />}
            {tab === 'copilot' && <CopilotTab investigationId={inv.data.id} canWrite={canManage} readOnly={inv.data.status === 'archived'} />}
          </>
        )}
      </LoadState>
    </div>
  )
}
