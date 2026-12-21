import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { BayesLedger } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, useLoad } from '../investigations/useLoad'
import { Button, Field, inputClass } from '../ui/Primitives'
import { lrText } from './chainsDisplay'

const W = 320, H = 130, L = 30, R = 10, T = 10, B = 20

/** Probability after each piece of evidence, from the first estimate; the stated estimate as a dashed line. */
function StepChart({ d }: { d: BayesLedger }) {
  const vals = [d.prior, ...d.entries.map((e) => e.after)]
  const x = (i: number) => L + (vals.length === 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (vals.length - 1))
  const y = (p: number) => T + ((100 - p) * (H - T - B)) / 100
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-xl" role="img"
      aria-label={`Implied probability goes from ${d.prior}% to ${d.implied}% over ${d.entries.length} item${d.entries.length === 1 ? '' : 's'} of evidence; stated ${d.stated}%`}>
      {[0, 50, 100].map((p) => (
        <g key={p}>
          <line x1={L} x2={W - R} y1={y(p)} y2={y(p)} className="stroke-charcoal-700" strokeWidth="1" />
          <text x={L - 4} y={y(p) + 3} textAnchor="end" className="fill-slate-500 text-[7px]">{p}%</text>
        </g>
      ))}
      <line x1={L} x2={W - R} y1={y(d.stated)} y2={y(d.stated)} className="stroke-status-warning" strokeWidth="1.5" strokeDasharray="4 3" />
      <text x={W - R} y={y(d.stated) - 3} textAnchor="end" className="fill-status-warning text-[7px]">stated {d.stated}%</text>
      {vals.length > 1 && <polyline points={vals.map((v, i) => `${x(i)},${y(v)}`).join(' ')} fill="none" className="stroke-accent-400" strokeWidth="2" strokeLinejoin="round" />}
      {vals.map((v, i) => (
        <g key={i}>
          <title>{i === 0 ? `First estimate: ${v}%` : `${d.entries[i - 1].label}: ${d.entries[i - 1].before}% → ${v}% (${lrText(d.entries[i - 1].lr, d.entries[i - 1].non_diagnostic)})`}</title>
          <circle cx={x(i)} cy={y(v)} r="8" fill="transparent" />
          <circle cx={x(i)} cy={y(v)} r={i === vals.length - 1 ? 4.5 : 3.5} className={i === 0 ? 'fill-slate-300 stroke-charcoal-900' : 'fill-accent-400 stroke-charcoal-900'} strokeWidth="2" />
        </g>
      ))}
      <text x={x(0)} y={H - 6} textAnchor="middle" className="fill-slate-500 text-[7px]">prior</text>
      {vals.length > 1 && <text x={x(vals.length - 1)} y={H - 6} textAnchor="middle" className="fill-slate-500 text-[7px]">now</text>}
    </svg>
  )
}

/** Weigh each piece of evidence against a key judgment: how likely it would be if the judgment were true, and if
 *  it were false. Their ratio moves the probability; evidence equally likely either way does not. */
export function BayesLedgerPanel({ investigationId, judgmentId, editable }: { investigationId: string; judgmentId: string; editable: boolean }) {
  const loaded = useLoad(() => api.chains.ledger(investigationId, judgmentId), [investigationId, judgmentId])
  const evidence = useLoad(() => (editable ? api.workspace.evidence(investigationId) : Promise.resolve([])), [investigationId, editable])
  const [latest, setLatest] = useState<BayesLedger | null>(null)
  const d = latest ?? (loaded.data && Array.isArray(loaded.data.entries) ? loaded.data : null)
  const [f, setF] = useState({ evidence: '', label: '', pt: 50, pf: 50, note: '' })
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const canAdd = editable && d?.status === 'open'
  const lr = f.pt / f.pf
  const named = !!(f.evidence || f.label.trim())

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const r = await api.chains.addEntry(investigationId, judgmentId, { evidence_id: f.evidence || null, label: f.label.trim(), p_if_true: f.pt, p_if_false: f.pf, note: f.note.trim() })
      setLatest(r); setF({ evidence: '', label: '', pt: 50, pf: 50, note: '' }); setStatus(`Weighed. The evidence now implies ${r.implied}%.`)
    } catch (err) { setError(errorText(err, 'Not added.')) }
  }
  async function remove(id: string) {
    setError(null)
    try { setLatest(await api.chains.deleteEntry(investigationId, judgmentId, id)); setStatus('Removed.') } catch (err) { setError(errorText(err, 'Not removed.')) }
  }

  return (
    <div className="mt-2 rounded border border-charcoal-700 p-3">
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={loaded.loading && !d} error={loaded.error}>
        {d && (
          <>
            <p className="text-xs text-slate-300">From the first estimate of <span className="font-mono">{d.prior}%</span>, the evidence as weighed implies <span className="font-mono text-sm font-semibold text-slate-100">{d.implied}%</span> ({d.implied_term}).</p>
            {d.gap_flag && <p className="mt-1 text-xs font-semibold text-status-warning">The stated estimate is {d.stated}%: {Math.abs(d.gap)} points {d.gap > 0 ? 'below' : 'above'} what the evidence implies. Revisit the estimate or the weights.</p>}
            {d.non_diagnostic > 0 && <p className="mt-1 text-xs text-slate-400">{d.non_diagnostic} item{d.non_diagnostic === 1 ? ' is' : 's are'} about as likely whether the judgment is true or false: relevant, perhaps, but not diagnostic.</p>}
            {d.entries.length > 0 && <div className="mt-2"><StepChart d={d} /></div>}
            {d.entries.length > 0 && (
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <caption className="sr-only">Evidence weighed against the judgment</caption>
                  <thead className="text-slate-400"><tr><th className="py-1 pr-2">Evidence</th><th className="pr-2">If true</th><th className="pr-2">If false</th><th className="pr-2">Weight</th><th className="pr-2">After</th>{canAdd && <th><span className="sr-only">Actions</span></th>}</tr></thead>
                  <tbody className="text-slate-200">
                    {d.entries.map((e) => (
                      <tr key={e.id} className="border-t border-charcoal-700 align-top">
                        <td className="py-1 pr-2">{e.label}{e.id === d.most_diagnostic && <span className="ml-1 rounded bg-accent-600 px-1 text-[10px] font-semibold text-white">most diagnostic</span>}{e.note && <div className="text-slate-400">{e.note}</div>}</td>
                        <td className="pr-2 font-mono">{e.p_if_true}%</td><td className="pr-2 font-mono">{e.p_if_false}%</td>
                        <td className={`pr-2 ${e.non_diagnostic ? 'text-slate-400' : e.direction === 'supports' ? 'text-status-good' : 'text-status-serious'}`}>{lrText(e.lr, e.non_diagnostic)}</td>
                        <td className="pr-2 font-mono">{e.after}%</td>
                        {canAdd && <td><button type="button" className="min-h-6 text-status-critical hover:underline" onClick={() => remove(e.id)} aria-label={`Remove ${e.label}`}>Remove</button></td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {canAdd && (
              <form onSubmit={add} aria-label="Weigh a piece of evidence" className="mt-3 space-y-2 border-t border-charcoal-700 pt-3">
                <div className="grid gap-2 sm:grid-cols-2">
                  <Field label="Evidence on this case"><select className={inputClass} value={f.evidence} onChange={(e) => setF({ ...f, evidence: e.target.value })}>
                    <option value="">None: describe it instead</option>{(evidence.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}
                  </select></Field>
                  <Field label="Or describe it"><input className={inputClass} value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} maxLength={300} /></Field>
                </div>
                <label className="block text-xs text-slate-300">If the judgment is true, how likely is this evidence? <span className="font-mono">{f.pt}%</span>
                  <input type="range" min={1} max={99} value={f.pt} onChange={(e) => setF({ ...f, pt: Number(e.target.value) })} className="mt-1 block w-full accent-accent-500" />
                </label>
                <label className="block text-xs text-slate-300">If it is false? <span className="font-mono">{f.pf}%</span>
                  <input type="range" min={1} max={99} value={f.pf} onChange={(e) => setF({ ...f, pf: Number(e.target.value) })} className="mt-1 block w-full accent-accent-500" />
                </label>
                <p className="text-xs text-slate-400">This evidence is {lrText(lr, Math.abs(Math.log10(lr)) < 0.1)}.</p>
                <Field label="Note (optional)"><input className={inputClass} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} maxLength={1000} /></Field>
                <Button type="submit" disabled={!named}>Weigh it</Button>
                {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
              </form>
            )}
          </>
        )}
      </LoadState>
    </div>
  )
}
