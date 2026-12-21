import { useState } from 'react'
import { api } from '../../api/client'
import type { RedactResult } from '../../types/workspace'
import { LoadState } from '../investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../investigations/useLoad'
import { Button, Card, Field, inputClass } from '../ui/Primitives'
import { REDACTION_CATEGORIES, parseTerms } from './warningDisplay'

function slug(title: string): string {
  return title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60) || 'case'
}

/** A one-page brief built from the case, with a redaction preview before anything leaves the platform. */
export function BriefingTab({ investigationId, canExport }: { investigationId: string; canExport: boolean }) {
  const brief = useLoad(() => api.intel.briefing(investigationId), [investigationId])
  const [categories, setCategories] = useState<string[]>(['person', 'email', 'phone'])
  const [terms, setTerms] = useState('')
  const [preview, setPreview] = useState<RedactResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)

  function toggle(key: string, on: boolean) {
    setCategories((c) => (on ? [...c, key] : c.filter((k) => k !== key)))
    setPreview(null)
  }

  async function run(exportIt: boolean) {
    setBusy(true); setError(null)
    try {
      const result = await api.intel.redactBriefing(investigationId, { categories, terms: parseTerms(terms), export: exportIt })
      setPreview(result)
      const total = result.counts.reduce((n, c) => n + c.count, 0)
      if (exportIt && brief.data) {
        const blob = new Blob([result.redacted_text], { type: 'text/markdown' })
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = `briefing-${slug(brief.data.title)}.md`
        document.body.appendChild(a); a.click(); a.remove()
        URL.revokeObjectURL(url)
        setStatus(`Briefing downloaded with ${total} redaction${total === 1 ? '' : 's'}.`)
      } else {
        setStatus(`Preview ready: ${total} redaction${total === 1 ? '' : 's'}.`)
      }
    } catch (err) {
      setError(errorText(err, 'The briefing could not be redacted.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <LoadState loading={brief.loading && !brief.data} error={brief.error}>
      {brief.data && (
        <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
          <Card>
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-lg font-semibold text-slate-100">Briefing</h2>
              <span className="text-xs text-slate-400">Built {fmtTime(brief.data.generated_at)}</span>
            </div>
            {preview ? (
              <div aria-label="Redacted briefing preview" className="max-h-[36rem] overflow-auto whitespace-pre-wrap rounded border border-charcoal-600 bg-charcoal-900/60 p-3 font-mono text-xs leading-relaxed text-slate-200">
                {preview.pieces.map((p, i) => p.category ? (
                  <span key={i} className="relative inline-block h-[1.1em] rounded-sm bg-black align-text-bottom ring-1 ring-slate-500" style={{ width: `${Math.min(p.text.length, 60)}ch` }} title={`Redacted: ${p.category}`}>
                    <span className="sr-only">[redacted {p.category}]</span>
                  </span>
                ) : <span key={i}>{p.text}</span>)}
              </div>
            ) : (
              <div className="space-y-4">
                {brief.data.sections.map((s) => (
                  <section key={s.key} aria-label={s.heading}>
                    <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">{s.heading}</h3>
                    {s.lines.length === 0 ? <p className="text-sm text-slate-500">Nothing recorded.</p> : (
                      <ul className="space-y-1 text-sm text-slate-200">
                        {s.lines.map((l, i) => <li key={i} className={s.key === 'bluf' ? 'text-base' : 'border-l-2 border-charcoal-600 pl-2'}>{l}</li>)}
                      </ul>
                    )}
                  </section>
                ))}
              </div>
            )}
          </Card>
          <Card>
            <h2 className="mb-1 text-sm font-semibold text-slate-200">Redact before sharing</h2>
            <p className="mb-3 text-xs text-slate-400">Pick what to black out, preview it, then download. Downloads are recorded in the audit log with the counts, never the text.</p>
            <fieldset className="space-y-1">
              <legend className="mb-1 text-xs font-medium text-slate-300">Redact</legend>
              {REDACTION_CATEGORIES.map((c) => (
                <label key={c.key} className="flex min-h-6 items-center gap-2 text-sm text-slate-200">
                  <input type="checkbox" checked={categories.includes(c.key)} onChange={(e) => toggle(c.key, e.target.checked)} />
                  {c.label}
                </label>
              ))}
            </fieldset>
            <div className="mt-3">
              <Field label="Other terms (comma or one per line)">
                <textarea className={inputClass} rows={3} value={terms} onChange={(e) => { setTerms(e.target.value); setPreview(null) }} placeholder="e.g. Operation name, a codeword" />
              </Field>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="secondary" disabled={busy} onClick={() => run(false)}>Preview redaction</Button>
              {preview && <Button variant="secondary" onClick={() => setPreview(null)}>Show original</Button>}
              {canExport && <Button disabled={busy} onClick={() => run(true)}>Download redacted (.md)</Button>}
            </div>
            {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
            <p role="status" className="mt-2 text-xs text-slate-300">{status}</p>
            {preview && (
              <ul aria-label="Redaction counts" className="mt-3 space-y-1 text-sm">
                {preview.counts.length === 0 ? <li className="text-slate-400">Nothing matched.</li> : preview.counts.map((c) => (
                  <li key={c.category} className="flex justify-between gap-2 text-slate-200"><span>{c.label}</span><span className="font-mono">{c.count}</span></li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </LoadState>
  )
}
