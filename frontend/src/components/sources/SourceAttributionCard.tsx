import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { useLoad, errorText } from '../investigations/useLoad'
import { Card } from '../ui/Primitives'
import { kindLabel } from './sourceDisplay'

/** Which registered source this evidence came from; changing it feeds the source's track record. */
export function SourceAttributionCard({ evidenceId, canWrite }: { evidenceId: string; canWrite: boolean }) {
  const current = useLoad(() => api.intelSources.ofEvidence(evidenceId), [evidenceId])
  const sources = useLoad(() => (canWrite ? api.intelSources.list() : Promise.resolve([])), [canWrite])
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const src = current.data && typeof current.data === 'object' && 'source' in current.data ? current.data.source : null
  const options = (Array.isArray(sources.data) ? sources.data : []).filter((s) => s.status !== 'retired' || s.id === src?.id)

  async function change(id: string) {
    setError(null)
    try {
      const r = await api.intelSources.attribute(evidenceId, id || null)
      setStatus(r.source ? `Attributed to ${r.source.codename}.` : 'Attribution cleared.')
      current.reload()
    } catch (err) { setError(errorText(err, 'The attribution was not saved.')) }
  }

  return (
    <Card>
      <h4 className="mb-2 text-sm font-semibold text-slate-200">Source</h4>
      {src ? (
        <p className="text-sm text-slate-200">
          <Link to={`/intel-sources/${src.id}`} className="font-mono text-accent-400 hover:underline">{src.codename}</Link>
          <span className="text-xs text-slate-400"> · {kindLabel(src.kind)}{src.stated_reliability ? ` · credited ${src.stated_reliability}` : ''}</span>
        </p>
      ) : <p className="text-sm text-slate-400">Not attributed to a registered source.</p>}
      {canWrite && (
        <label className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">Attribute to
          <select className="rounded border border-charcoal-600 bg-charcoal-900 px-2 py-1 text-sm text-slate-200" value={src?.id ?? ''} onChange={(e) => change(e.target.value)}>
            <option value="">No source</option>
            {options.map((s) => <option key={s.id} value={s.id}>{s.codename} ({kindLabel(s.kind)})</option>)}
          </select>
        </label>
      )}
      {error && <p role="alert" className="mt-1 text-xs text-status-critical">{error}</p>}
      <p role="status" className="sr-only">{status}</p>
    </Card>
  )
}
