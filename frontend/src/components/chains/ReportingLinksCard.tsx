import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { EvidenceReportingLinks, ReportingRelation } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { RELATIONS, relationVerb } from './chainsDisplay'

/** Where this report came from, and which reports repeat it: the raw material for spotting false corroboration. */
export function ReportingLinksCard({ investigationId, evidenceId, canWrite, onChanged }: { investigationId: string; evidenceId: string; canWrite: boolean; onChanged?: () => void }) {
  const loaded = useLoad(() => api.chains.linksOf(evidenceId), [evidenceId])
  const caseEvidence = useLoad(() => (canWrite ? api.workspace.evidence(investigationId) : Promise.resolve([])), [investigationId, canWrite])
  const [latest, setLatest] = useState<EvidenceReportingLinks | null>(null)
  const data = latest ?? (loaded.data && Array.isArray(loaded.data.sources) ? loaded.data : null)
  const [f, setF] = useState({ source: '', relation: 'repeats' as ReportingRelation, note: '' })
  const [error, setError] = useState<string | null>(null)
  const linked = new Set(data?.sources.map((s) => s.other.id))
  const options = (caseEvidence.data ?? []).filter((e) => e.id !== evidenceId && !linked.has(e.id))

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { setLatest(await api.chains.link(evidenceId, { source_evidence_id: f.source, relation: f.relation, note: f.note.trim() })); setF({ ...f, source: '', note: '' }); onChanged?.() }
    catch (err) { setError(errorText(err, 'Not linked.')) }
  }
  async function remove(id: string) {
    setError(null)
    try { setLatest(await api.chains.unlink(evidenceId, id)); onChanged?.() } catch (err) { setError(errorText(err, 'Not removed.')) }
  }

  return (
    <Card>
      <h4 className="mb-2 text-sm font-semibold text-slate-200">Reporting chain</h4>
      <LoadState loading={loaded.loading && !data} error={loaded.error}>
        {data && (
          <div className="space-y-2 text-sm">
            {data.sources.length === 0 && data.repeated_by.length === 0 && <p className="text-xs text-slate-400">Not linked to other reports. If this report repeats or cites another, say so: two reports from one origin are not corroboration.</p>}
            {data.sources.length > 0 && (
              <ul aria-label="Comes from" className="space-y-1">
                {data.sources.map((s) => (
                  <li key={s.id} className="flex flex-wrap items-baseline gap-2 text-slate-200">
                    <span className="text-xs text-slate-400">This report {relationVerb(s.relation)}</span><span>{s.other.title}</span>
                    {s.note && <span className="text-xs text-slate-400">({s.note})</span>}
                    {canWrite && <button type="button" className="min-h-6 text-xs text-status-critical hover:underline" onClick={() => remove(s.id)} aria-label={`Remove link to ${s.other.title}`}>Remove</button>}
                  </li>
                ))}
              </ul>
            )}
            {data.repeated_by.length > 0 && (
              <ul aria-label="Repeated by" className="space-y-1">
                {data.repeated_by.map((s) => <li key={s.id} className="text-slate-200"><span>{s.other.title}</span> <span className="text-xs text-slate-400">{relationVerb(s.relation)} this report</span></li>)}
              </ul>
            )}
          </div>
        )}
      </LoadState>
      {canWrite && (
        <form onSubmit={add} aria-label="Link to a source report" className="mt-3 grid gap-2 border-t border-charcoal-700 pt-3 sm:grid-cols-[auto_1fr]">
          <Field label="This report"><select className={inputClass} value={f.relation} onChange={(e) => setF({ ...f, relation: e.target.value as ReportingRelation })}>{RELATIONS.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select></Field>
          <Field label="Source report"><select className={inputClass} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} required>
            <option value="">Choose evidence on this case</option>{options.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}
          </select></Field>
          <div className="sm:col-span-2"><Field label="Note (optional)"><input className={inputClass} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} maxLength={500} /></Field></div>
          <div><Button type="submit" disabled={!f.source}>Link</Button></div>
          {error && <p role="alert" className="text-sm text-status-critical sm:col-span-2">{error}</p>}
        </form>
      )}
    </Card>
  )
}
