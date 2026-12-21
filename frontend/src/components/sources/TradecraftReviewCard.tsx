import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { TradecraftOverview, TradecraftRating } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { RATINGS, ratingMeta } from './sourceDisplay'

function SignalMark({ ok }: { ok: boolean | null }) {
  const [glyph, tone, label] = ok === true ? ['✓', 'text-status-good', 'Signal present'] : ok === false ? ['!', 'text-status-warning', 'Signal missing'] : ['–', 'text-slate-500', 'No signal either way']
  return <span className={`inline-block w-4 text-center font-semibold ${tone}`} title={label}><span aria-hidden="true">{glyph}</span><span className="sr-only">{label}: </span></span>
}

/** Review of the case against the nine ICD 203 analytic standards, with the platform's signals beside each. */
export function TradecraftReviewCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const loaded = useLoad(() => api.intelSources.review(investigationId), [investigationId])
  const [latest, setLatest] = useState<TradecraftOverview | null>(null)
  const data = latest ?? (loaded.data && Array.isArray(loaded.data.standards) ? loaded.data : null)
  const [open, setOpen] = useState(false)
  const [ratings, setRatings] = useState<Record<string, { rating: TradecraftRating | ''; comment: string }>>({})
  const [summary, setSummary] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const last = data?.reviews[0]
  const complete = data ? data.standards.every((s) => ratings[s.key]?.rating) : false

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const body = Object.fromEntries(Object.entries(ratings).map(([k, v]) => [k, { rating: v.rating, comment: v.comment.trim() }]))
      const r = await api.intelSources.addReview(investigationId, { ratings: body, summary: summary.trim() })
      setLatest(r); setOpen(false); setRatings({}); setSummary('')
      setStatus(`Review recorded: ${r.latest_score ?? 'n/a'}%.`)
    } catch (err) { setError(errorText(err, 'The review was not saved.')) }
  }

  const set = (key: string, patch: Partial<{ rating: TradecraftRating | ''; comment: string }>) =>
    setRatings((r) => ({ ...r, [key]: { ...(r[key] ?? { rating: '', comment: '' }), ...patch } }))

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">Tradecraft review (ICD 203)</h2>
        {data?.latest_score != null && <p className="text-xs text-slate-300">Latest score <span className="font-mono text-base font-semibold text-slate-100">{data.latest_score}%</span>{last?.self_review && ' (self-review)'}</p>}
      </div>
      <p role="status" className="sr-only">{status}</p>
      <LoadState loading={loaded.loading && !data} error={loaded.error}>
        {data && (
          <>
            <ol aria-label="Analytic standards" className="divide-y divide-charcoal-700">
              {data.standards.map((s, i) => {
                const sig = data.signals[s.key]
                const r = last?.ratings[s.key]
                const meta = r ? ratingMeta(r.rating) : null
                return (
                  <li key={s.key} className="py-2">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-sm text-slate-100">{i + 1}. {s.title}</h3>
                      {meta && <span className={`text-xs font-semibold ${meta.tone}`}>{meta.label}</span>}
                    </div>
                    {sig && <p className="mt-0.5 text-xs text-slate-300"><SignalMark ok={sig.ok} />{sig.text}</p>}
                    {r?.comment && <p className="mt-0.5 border-l-2 border-charcoal-600 pl-2 text-xs text-slate-400">{r.comment}</p>}
                    {open && (
                      <div className="mt-2 grid gap-2 sm:grid-cols-[auto_1fr] sm:items-center">
                        <fieldset className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-200">
                          <legend className="sr-only">{s.title}</legend>
                          {RATINGS.map((x) => (
                            <label key={x.key} className="flex min-h-6 items-center gap-1">
                              <input type="radio" name={`rate-${s.key}`} checked={ratings[s.key]?.rating === x.key} onChange={() => set(s.key, { rating: x.key })} />{x.short}
                            </label>
                          ))}
                        </fieldset>
                        <input aria-label={`Comment on ${s.title}`} className={inputClass} value={ratings[s.key]?.comment ?? ''} maxLength={1000}
                          placeholder={ratings[s.key]?.rating === 'partially' || ratings[s.key]?.rating === 'not_met' ? 'What is missing? (required)' : 'Comment (optional)'}
                          onChange={(e) => set(s.key, { comment: e.target.value })} />
                      </div>
                    )}
                  </li>
                )
              })}
            </ol>
            {last && !open && <p className="mt-2 text-xs text-slate-400">Last reviewed by {last.reviewer_name}, {fmtTime(last.created_at).slice(0, 16)}{last.summary ? `: ${last.summary}` : ''}. {data.reviews.length} review{data.reviews.length === 1 ? '' : 's'} in all.</p>}
            {editable && !open && <div className="mt-3"><Button variant="secondary" onClick={() => setOpen(true)}>Review this case</Button></div>}
            {open && (
              <form onSubmit={submit} aria-label="Tradecraft review" className="mt-3 space-y-2 border-t border-charcoal-700 pt-3">
                <Field label="Summary (optional)"><textarea className={inputClass} rows={2} value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={4000} /></Field>
                <div className="flex gap-2"><Button type="submit" disabled={!complete}>Record review</Button><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button></div>
                {!complete && <p className="text-xs text-slate-400">Rate all nine standards to record the review.</p>}
                {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
              </form>
            )}
          </>
        )}
      </LoadState>
    </Card>
  )
}
