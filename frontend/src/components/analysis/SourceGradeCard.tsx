import { useState } from 'react'
import { api } from '../../api/client'
import type { EvidenceDetail } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { errorText } from '../investigations/useLoad'
import { CREDIBILITY, RELIABILITY, gradeText } from './achDisplay'

/** Admiralty grading of one evidence item: how reliable the source is (A–F) and how credible this
 *  piece of information is (1–6), judged separately. */
export function SourceGradeCard({ evidence, canWrite, onChanged }: { evidence: EvidenceDetail; canWrite: boolean; onChanged: () => void }) {
  const [reliability, setReliability] = useState(evidence.source_reliability ?? '')
  const [credibility, setCredibility] = useState(evidence.info_credibility ?? '')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const grade = gradeText(evidence.source_reliability, evidence.info_credibility)
  const dirty = reliability !== (evidence.source_reliability ?? '') || credibility !== (evidence.info_credibility ?? '')

  async function save() {
    setBusy(true)
    setError(null)
    try {
      const r = await api.workspace.setEvidenceGrade(evidence.id, { source_reliability: reliability || null, info_credibility: credibility || null })
      setStatus(r.grade ? `Graded ${r.grade}.` : 'Grade cleared.')
      onChanged()
    } catch (err) {
      setError(errorText(err, 'Could not save the grade.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <div className={`flex h-12 w-14 items-center justify-center rounded-md border font-mono text-lg font-semibold ${grade ? 'border-accent-500 text-slate-100' : 'border-dashed border-charcoal-600 text-slate-400'}`} aria-hidden="true">
          {grade ?? '—'}
        </div>
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-slate-200">Source grade</h3>
          <p className="text-xs text-slate-400">
            {grade ? (
              <>Grade {grade}: {RELIABILITY.find((r) => r.value === evidence.source_reliability)?.label ?? 'source not judged'}; {CREDIBILITY.find((c) => c.value === evidence.info_credibility)?.label?.toLowerCase() ?? 'information not judged'}.</>
            ) : 'Not graded. Grade the source and the information separately.'}
          </p>
        </div>
      </div>
      {canWrite && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <Field label="Source reliability">
            <select className={inputClass} value={reliability} onChange={(e) => setReliability(e.target.value)}>
              <option value="">Not graded</option>
              {RELIABILITY.map((r) => <option key={r.value} value={r.value}>{r.value} – {r.label}</option>)}
            </select>
          </Field>
          <Field label="Information credibility">
            <select className={inputClass} value={credibility} onChange={(e) => setCredibility(e.target.value)}>
              <option value="">Not graded</option>
              {CREDIBILITY.map((c) => <option key={c.value} value={c.value}>{c.value} – {c.label}</option>)}
            </select>
          </Field>
          <Button variant="secondary" onClick={save} disabled={busy || !dirty}>Save grade</Button>
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
      <p role="status" className="sr-only">{status}</p>
    </Card>
  )
}
