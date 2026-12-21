import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { AchMatrix, AchRating, AchWeight, EvidenceDetail } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { errorText } from '../investigations/useLoad'
import { RATINGS, WEIGHTS, barWidth, ratingLabel, ratingTone } from './achDisplay'

const STATUS_LABEL = { open: 'Open', favoured: 'Favoured', rejected: 'Rejected' } as const

/** Analysis of Competing Hypotheses (Heuer): every item of evidence is rated against every hypothesis,
 *  and the hypothesis with the least weighted evidence AGAINST it leads; consistency alone proves little. */
export function AchMatrixCard({ investigationId, matrix, evidence, editable, onMatrix }: {
  investigationId: string
  matrix: AchMatrix
  evidence: EvidenceDetail[]
  editable: boolean
  onMatrix: (m: AchMatrix) => void
}) {
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [hypTitle, setHypTitle] = useState('')
  const [itemLabel, setItemLabel] = useState('')
  const [itemWeight, setItemWeight] = useState<AchWeight>('medium')
  const [itemEvidence, setItemEvidence] = useState('')

  async function run(action: () => Promise<AchMatrix>, done?: string) {
    setError(null)
    try {
      onMatrix(await action())
      if (done) setStatus(done)
    } catch (err) {
      setError(errorText(err, 'The change was not saved.'))
    }
  }

  function addHypothesis(e: FormEvent) {
    e.preventDefault()
    const title = hypTitle.trim()
    if (!title) return
    void run(() => api.analysis.addHypothesis(investigationId, { title }), `Hypothesis “${title}” added.`).then(() => setHypTitle(''))
  }

  function addItem(e: FormEvent) {
    e.preventDefault()
    const label = itemLabel.trim() || evidence.find((x) => x.id === itemEvidence)?.title || ''
    if (!label) return
    void run(() => api.analysis.addItem(investigationId, { label, weight: itemWeight, evidence_id: itemEvidence || null }), `Evidence row “${label}” added.`)
      .then(() => { setItemLabel(''); setItemEvidence(''); setItemWeight('medium') })
  }

  const hyps = matrix.hypotheses
  const maxInconsistency = Math.max(0, ...hyps.map((h) => h.score.inconsistency))
  const leader = hyps.find((h) => h.id === matrix.summary.least_inconsistent)
  const rankOf = (id: string) => matrix.ranking.indexOf(id)

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Competing hypotheses</h2>
        <p className="text-xs text-slate-400">Rate each row against every hypothesis. The one with the least evidence against it leads.</p>
      </div>

      {hyps.length > 0 && matrix.items.length > 0 && (
        <div className="mb-3 grid gap-2 sm:grid-cols-3" aria-label="Matrix summary">
          <div className="rounded-md border border-charcoal-700 px-3 py-2">
            <div className="text-xs text-slate-400">Least inconsistent</div>
            <div className="text-sm font-semibold text-slate-100">{leader ? leader.title : 'No clear leader'}</div>
            {!leader && <div className="text-xs text-slate-400">The ratings do not separate the live hypotheses yet.</div>}
          </div>
          <div className="rounded-md border border-charcoal-700 px-3 py-2">
            <div className="text-xs text-slate-400">Non-diagnostic rows</div>
            <div className="text-sm font-semibold text-slate-100">{matrix.summary.non_diagnostic_items}</div>
            <div className="text-xs text-slate-400">Rated the same for every hypothesis: they cannot tell them apart.</div>
          </div>
          <div className="rounded-md border border-charcoal-700 px-3 py-2">
            <div className="text-xs text-slate-400">Unrated cells</div>
            <div className="text-sm font-semibold text-slate-100">{matrix.summary.unrated_cells} of {matrix.summary.cells}</div>
          </div>
        </div>
      )}

      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      <p role="status" className="sr-only">{status}</p>

      {(hyps.length < 2 || matrix.items.length === 0) && (
        <p className="mb-2 text-sm text-slate-400">
          {hyps.length === 0 ? 'No hypotheses yet. ' : ''}{matrix.items.length === 0 ? 'No evidence rows yet. ' : ''}
          ACH needs at least two hypotheses and a few rows of evidence or argument.
        </p>
      )}
      {(hyps.length > 0 || matrix.items.length > 0) && (
        <div role="region" aria-label="ACH matrix" tabIndex={0} className="relative overflow-x-auto rounded-md border border-charcoal-700 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-accent-500">
          <table className="w-full min-w-[36rem] border-collapse text-sm">
            <caption className="sr-only">Evidence rated against each hypothesis; the last row is the weighted inconsistency score (lower is better).</caption>
            <thead>
              <tr className="border-b border-charcoal-700 bg-charcoal-900/60 text-left align-bottom">
                <th scope="col" className="min-w-[10rem] px-3 py-2 text-xs font-medium text-slate-400">Evidence or argument</th>
                <th scope="col" className="px-2 py-2 text-xs font-medium text-slate-400">Weight</th>
                {hyps.map((h) => (
                  <th key={h.id} scope="col" className={`min-w-[8.5rem] px-2 py-2 align-bottom ${h.status === 'rejected' ? 'opacity-60' : ''}`}>
                    <div className={`text-sm font-semibold text-slate-100 ${h.status === 'rejected' ? 'line-through' : ''}`}>{h.title}</div>
                    {editable ? (
                      <div className="mt-1 flex items-center gap-1">
                        <select aria-label={`Status of hypothesis ${h.title}`} className="rounded border border-charcoal-600 bg-charcoal-900 px-1 py-0.5 text-xs text-slate-300"
                          value={h.status} onChange={(e) => run(() => api.analysis.updateHypothesis(investigationId, h.id, { status: e.target.value }), `${h.title}: ${e.target.value}.`)}>
                          {Object.entries(STATUS_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                        </select>
                        <button type="button" aria-label={`Remove hypothesis ${h.title}`} className="min-h-6 px-1 text-xs text-status-critical hover:underline"
                          onClick={() => run(() => api.analysis.deleteHypothesis(investigationId, h.id), `Hypothesis ${h.title} removed.`)}>Remove</button>
                      </div>
                    ) : (
                      <div className="text-xs text-slate-400">{STATUS_LABEL[h.status]}</div>
                    )}
                  </th>
                ))}
                {editable && <th scope="col" className="px-2 py-2"><span className="sr-only">Actions</span></th>}
              </tr>
            </thead>
            <tbody>
              {matrix.items.map((it) => (
                <tr key={it.id} className="border-b border-charcoal-700/70">
                  <th scope="row" className="min-w-[10rem] px-3 py-2 text-left align-top font-normal">
                    <div className="text-slate-200">{it.label}</div>
                    <div className="mt-0.5 flex flex-wrap gap-1.5 text-xs text-slate-400">
                      {it.evidence_title && it.evidence_title !== it.label && <span>Evidence: {it.evidence_title}</span>}
                      {it.evidence_grade && <span className="rounded border border-charcoal-600 px-1 font-mono text-slate-300" title="Admiralty grade">{it.evidence_grade}</span>}
                      {it.diagnostic === false && <span className="rounded border border-status-warning/60 px-1 text-status-warning">non-diagnostic</span>}
                    </div>
                  </th>
                  <td className="px-2 py-2 align-top">
                    {editable ? (
                      <select aria-label={`Weight of ${it.label}`} className="rounded border border-charcoal-600 bg-charcoal-900 px-1 py-0.5 text-xs text-slate-300"
                        value={it.weight} onChange={(e) => run(() => api.analysis.updateItem(investigationId, it.id, { weight: e.target.value as AchWeight }))}>
                        {WEIGHTS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
                      </select>
                    ) : <span className="text-xs text-slate-300">{WEIGHTS.find((w) => w.value === it.weight)?.label}</span>}
                  </td>
                  {hyps.map((h) => {
                    const r = it.ratings[h.id]
                    return (
                      <td key={h.id} className={`px-2 py-2 align-top ${ratingTone(r)} ${h.status === 'rejected' ? 'opacity-60' : ''}`}>
                        {editable ? (
                          <select aria-label={`${it.label} against ${h.title}`} title={ratingLabel(r)}
                            className="w-full rounded border border-charcoal-600 bg-charcoal-900/80 px-1 py-0.5 font-mono text-xs text-slate-200"
                            value={r ?? ''} onChange={(e) => run(() => api.analysis.setRating(investigationId, { item_id: it.id, hypothesis_id: h.id, rating: (e.target.value || null) as AchRating | null }))}>
                            <option value="">–</option>
                            {RATINGS.map((x) => <option key={x.value} value={x.value}>{x.value} · {x.label}</option>)}
                          </select>
                        ) : (
                          <span className="font-mono text-xs text-slate-200" title={ratingLabel(r)}>{r ?? '–'}{' '}<span className="sr-only">({ratingLabel(r)})</span></span>
                        )}
                      </td>
                    )
                  })}
                  {editable && (
                    <td className="px-2 py-2 text-right align-top">
                      <button type="button" aria-label={`Remove row ${it.label}`} className="min-h-6 px-1 text-xs text-status-critical hover:underline"
                        onClick={() => run(() => api.analysis.deleteItem(investigationId, it.id), `Row ${it.label} removed.`)}>Remove</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-charcoal-900/60">
                <th scope="row" colSpan={2} className="px-3 py-2 text-left text-xs font-medium text-slate-400">
                  Weighted inconsistency <span className="font-normal">(lower is better)</span>
                </th>
                {hyps.map((h) => {
                  const rank = rankOf(h.id)
                  return (
                    <td key={h.id} className="px-2 py-2 align-top">
                      <div className="flex items-baseline gap-1.5">
                        <span className="font-mono text-sm font-semibold text-slate-100">{h.score.inconsistency}</span>
                        {h.id === matrix.summary.least_inconsistent && <span className="rounded bg-accent-600 px-1.5 text-[11px] font-medium text-white">leads</span>}
                        {h.status === 'rejected' && <span className="text-[11px] text-slate-400">rejected</span>}
                        {rank >= 0 && h.id !== matrix.summary.least_inconsistent && <span className="text-[11px] text-slate-400">#{rank + 1}</span>}
                      </div>
                      <div className="mt-1 h-1.5 w-full rounded-full bg-charcoal-700" aria-hidden="true">
                        <div className="h-1.5 rounded-full bg-status-critical/80" style={{ width: `${barWidth(h.score.inconsistency, maxInconsistency)}%` }} />
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-400">{h.score.inconsistent_items} against · {h.score.rated} rated</div>
                    </td>
                  )
                })}
                {editable && <td />}
              </tr>
            </tfoot>
          </table>
        </div>
      )}

      <details className="mt-2 text-xs text-slate-400">
        <summary className="cursor-pointer py-1 text-slate-300">How the score works</summary>
        <p className="mt-1">Each “I” counts 1 and each “II” counts 2, times the row’s weight (low ½, medium 1, high 2). Consistent ratings break ties only: evidence that fits every hypothesis does not help choose between them. Rejected hypotheses stay visible but leave the ranking.</p>
        <ul className="mt-1 flex flex-wrap gap-x-3 gap-y-1">{RATINGS.map((r) => <li key={r.value}><span className="font-mono text-slate-200">{r.value}</span> {r.label}</li>)}</ul>
      </details>

      {editable && (
        <div className="mt-3 space-y-3 border-t border-charcoal-700 pt-3">
          <form onSubmit={addHypothesis} aria-label="Add a hypothesis" className="flex flex-wrap items-end gap-2">
            <div className="min-w-[12rem] flex-1"><Field label="New hypothesis"><input className={inputClass} value={hypTitle} onChange={(e) => setHypTitle(e.target.value)} maxLength={200} placeholder="e.g. An insider opened the gate" /></Field></div>
            <Button type="submit" variant="secondary" disabled={!hypTitle.trim() || hyps.length >= 12}>Add hypothesis</Button>
          </form>
          <form onSubmit={addItem} aria-label="Add an evidence row" className="flex flex-wrap items-end gap-2">
            <div className="min-w-[12rem] flex-[2_1_16rem]"><Field label="New row (evidence or argument)"><input className={inputClass} value={itemLabel} onChange={(e) => setItemLabel(e.target.value)} maxLength={300} placeholder="e.g. Badge used at 02:10" /></Field></div>
            {evidence.length > 0 && (
              <Field label="Case evidence (optional)">
                <select className={inputClass} value={itemEvidence} onChange={(e) => setItemEvidence(e.target.value)}>
                  <option value="">None</option>
                  {evidence.map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
                </select>
              </Field>
            )}
            <Field label="Weight">
              <select className={inputClass} value={itemWeight} onChange={(e) => setItemWeight(e.target.value as AchWeight)}>
                {WEIGHTS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
              </select>
            </Field>
            <Button type="submit" variant="secondary" disabled={(!itemLabel.trim() && !itemEvidence) || matrix.items.length >= 60}>Add row</Button>
          </form>
        </div>
      )}
    </Card>
  )
}
