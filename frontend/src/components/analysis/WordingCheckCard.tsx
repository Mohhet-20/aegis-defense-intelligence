import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { WordingResult } from '../../types/workspace'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { errorText } from '../investigations/useLoad'
import { FINDING_LABEL, segment } from './wordingSpans'

/** Estimative-language check: maps probability words to the ICD 203 scale, so a reader knows what
 *  "likely" means, and flags hedges that give no probability at all. Nothing is stored. */
export function WordingCheckCard({ initialText }: { initialText: string }) {
  const [text, setText] = useState('')
  const [checked, setChecked] = useState('')
  const [confidence, setConfidence] = useState('')
  const [result, setResult] = useState<WordingResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function check(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const snapshot = text
      setResult(await api.analysis.checkWording({ text: snapshot, ...(confidence ? { stated_confidence: confidence } : {}) }))
      setChecked(snapshot)
    } catch (err) {
      setError(errorText(err, 'The check failed.'))
    } finally {
      setBusy(false)
    }
  }

  const used = new Map<string, number>()
  for (const t of result?.terms ?? []) used.set(t.band.label, (used.get(t.band.label) ?? 0) + 1)
  const range = result?.summary.implied_range

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Wording check</h2>
        <p className="text-xs text-slate-400">Probability words mapped to the ICD 203 scale. Nothing is saved.</p>
      </div>
      <form onSubmit={check} aria-label="Check estimative language" className="space-y-2">
        <Field label="Assessment text"><textarea className={inputClass} rows={4} value={text} onChange={(e) => setText(e.target.value)} maxLength={20000} required placeholder="Paste a judgement, e.g. “The intruder was very likely an insider.”" /></Field>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Stated confidence">
            <select className={inputClass} value={confidence} onChange={(e) => setConfidence(e.target.value)}>
              <option value="">Not stated</option>
              <option value="low">Low</option>
              <option value="moderate">Moderate</option>
              <option value="high">High</option>
            </select>
          </Field>
          <Button type="submit" disabled={busy || !text.trim()}>{busy ? 'Checking…' : 'Check wording'}</Button>
          {initialText && !text && <Button variant="secondary" onClick={() => setText(initialText)}>Use the case description</Button>}
        </div>
      </form>
      {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}

      {result && (
        <div className="mt-3 space-y-3 border-t border-charcoal-700 pt-3" aria-live="polite">
          <p className="text-sm text-slate-300">
            {result.summary.probability_terms} probability {result.summary.probability_terms === 1 ? 'term' : 'terms'}, {result.summary.vague_hedges} vague {result.summary.vague_hedges === 1 ? 'hedge' : 'hedges'}
            {range ? `; the wording spans ${range[0]}–${range[1]}%.` : '.'}
          </p>
          <div className="rounded-md border border-charcoal-700 bg-charcoal-900/50 p-3 text-sm leading-relaxed text-slate-200" aria-label="Checked text">
            {segment(checked, result).map((p, i) =>
              p.kind === 'plain' ? <span key={i}>{p.text}</span>
                : p.kind === 'term' ? <mark key={i} className="rounded bg-accent-500/15 px-0.5 text-slate-100 underline decoration-accent-400 decoration-2 underline-offset-2" title={`${p.band}: ${p.range}`}>{p.text}<span className="text-[11px] text-accent-400"> {p.range}</span></mark>
                  : <mark key={i} className="rounded bg-status-warning/15 px-0.5 text-slate-100 underline decoration-status-warning decoration-dotted decoration-2 underline-offset-2" title="Gives no probability">{p.text}{' '}<span className="sr-only">(vague)</span></mark>,
            )}
          </div>
          {result.findings.length > 0 ? (
            <ul aria-label="Wording findings" className="space-y-1.5">
              {result.findings.map((f, i) => (
                <li key={i} className="rounded-md border border-status-warning/40 px-3 py-1.5 text-sm">
                  <span className="font-medium text-status-warning">{FINDING_LABEL[f.kind] ?? f.kind}. </span>
                  <span className="text-slate-300">{f.message}</span>
                  {f.sentence && <div className="mt-0.5 text-xs italic text-slate-400">“{f.sentence}”</div>}
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-status-good">No wording problems found.</p>}
          <figure>
            <figcaption className="mb-1 text-xs font-medium text-slate-400">ICD 203 probability scale</figcaption>
            <ul className="space-y-1">
              {result.summary.scale.map((b) => {
                const n = used.get(b.label) ?? 0
                return (
                  <li key={b.label} className="grid grid-cols-[8.5rem_1fr_3.5rem] items-center gap-2 text-xs sm:grid-cols-[10rem_1fr_4rem]">
                    <span className={n ? 'font-medium text-slate-100' : 'text-slate-400'}>{b.label}</span>
                    <span className="relative h-2 rounded-full bg-charcoal-700" aria-hidden="true">
                      <span className={`absolute inset-y-0 rounded-full ${n ? 'bg-accent-500' : 'bg-slate-500/40'}`} style={{ left: `${b.min}%`, width: `${Math.max(2, b.max - b.min)}%` }} />
                    </span>
                    <span className="text-right text-slate-400">{b.min}–{b.max}%{n ? <span className="text-slate-200"> ×{n}</span> : null}</span>
                  </li>
                )
              })}
            </ul>
          </figure>
        </div>
      )}
    </Card>
  )
}
