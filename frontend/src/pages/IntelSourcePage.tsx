import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../components/investigations/useLoad'
import { TrackRecordChart } from '../components/sources/TrackRecordChart'
import { CREDIBILITY_LABEL, RELIABILITY, STATUSES, flagText, kindLabel, statusMeta } from '../components/sources/sourceDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'
import type { IntelSourceDetail, IntelSourceStatus } from '../types/workspace'

function EditForm({ s, onSaved }: { s: IntelSourceDetail; onSaved: (d: IntelSourceDetail, msg: string) => void }) {
  const [status, setStatus] = useState<IntelSourceStatus>(s.status)
  const [rel, setRel] = useState(s.stated_reliability ?? '')
  const [description, setDescription] = useState(s.description)
  const [error, setError] = useState<string | null>(null)
  async function save(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { onSaved(await api.intelSources.update(s.id, { status, stated_reliability: rel || null, description: description.trim() }), `${s.codename} saved.`) }
    catch (err) { setError(errorText(err, 'The source was not saved.')) }
  }
  return (
    <form onSubmit={save} aria-label={`Edit ${s.codename}`} className="space-y-2">
      <Field label="Status"><select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value as IntelSourceStatus)}>{STATUSES.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select></Field>
      <Field label="Credited reliability"><select className={inputClass} value={rel} onChange={(e) => setRel(e.target.value)}><option value="">Not credited</option>{RELIABILITY.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select></Field>
      <Field label="Description"><textarea className={inputClass} rows={3} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} /></Field>
      <Button type="submit">Save</Button>
      {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
    </form>
  )
}

/** One source: its credited reliability against its track record, month by month, and the reporting behind it. */
export function IntelSourcePage() {
  const { sourceId = '' } = useParams<{ sourceId: string }>()
  const { user } = useAuth()
  const navigate = useNavigate()
  const editable = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const loaded = useLoad(() => api.intelSources.get(sourceId), [sourceId])
  const [latest, setLatest] = useState<IntelSourceDetail | null>(null)
  const s = latest?.id === sourceId ? latest : loaded.data
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function remove() {
    setError(null)
    try { await api.intelSources.remove(sourceId); navigate('/intel-sources') } catch (err) { setError(errorText(err, 'The source was not deleted.')) }
  }

  return (
    <LoadState loading={loaded.loading && !s} error={loaded.error}>
      {s && (() => {
        const st = statusMeta(s.status)
        const flag = flagText(s.record, s.stated_reliability)
        const maxCred = Math.max(1, ...Object.values(s.record.credibility))
        return (
          <div>
            <PageHeader title={s.codename} description={<><Link to="/intel-sources" className="text-accent-400 hover:underline">Source registry</Link> / {kindLabel(s.kind)} source{s.handler_name ? `, handled by ${s.handler_name}` : ''}</>} />
            <p role="status" className="sr-only">{msg}</p>
            <div className="mb-4 flex flex-wrap items-center gap-3">
              <span className={`rounded border px-2 py-0.5 text-xs ${st.tone}`}>{st.label}</span>
              {s.description && <span className="text-sm text-slate-300">{s.description}</span>}
            </div>
            {flag && <p className="mb-4 rounded-md border border-status-warning/60 bg-status-warning/10 px-3 py-2 text-sm text-status-warning">{flag}</p>}
            <div className="mb-4 grid gap-3 sm:grid-cols-4" aria-label="Track record">
              {([['Credited reliability', s.stated_reliability ?? '–'], ['Corroborated', s.record.corroboration_rate === null ? '–' : `${s.record.corroboration_rate}%`],
                ['Graded reports', `${s.record.graded} of ${s.evidence_count}`], ['Refuted (graded 5)', String(s.record.refuted)]] as [string, string][]).map(([k, v]) => (
                <div key={k} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3"><div className="text-xs text-slate-400">{k}</div><div className="font-mono text-2xl font-semibold text-slate-100">{v}</div></div>
              ))}
            </div>
            <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
              <div className="space-y-4">
                <Card>
                  <h2 className="mb-2 text-sm font-semibold text-slate-200">Corroboration by month</h2>
                  <TrackRecordChart record={s.record} />
                  <p className="mt-1 text-xs text-slate-400">Share of graded reports rated 1 (confirmed) or 2 (probably true); 6 “cannot be judged” is left out. The record is judged once there are {s.record.min_graded}.</p>
                </Card>
                <Card>
                  <h2 className="mb-2 text-sm font-semibold text-slate-200">How its reporting was graded</h2>
                  <ul aria-label="Credibility grades" className="space-y-1.5">
                    {(['1', '2', '3', '4', '5', '6'] as const).map((c) => (
                      <li key={c} className="grid grid-cols-[9rem_1fr_2rem] items-center gap-2 text-sm">
                        <span className="text-slate-300">{c}: {CREDIBILITY_LABEL[c]}</span>
                        <span className="h-2 rounded-full bg-charcoal-700" aria-hidden="true"><span className="block h-2 rounded-full bg-accent-500" style={{ width: `${(s.record.credibility[c] / maxCred) * 100}%` }} /></span>
                        <span className="text-right font-mono text-slate-100">{s.record.credibility[c]}</span>
                      </li>
                    ))}
                  </ul>
                </Card>
                <Card>
                  <h2 className="mb-2 text-sm font-semibold text-slate-200">Reporting ({s.evidence_count})</h2>
                  {s.hidden_evidence > 0 && <p className="mb-2 text-xs text-slate-400">{s.hidden_evidence} restricted item{s.hidden_evidence === 1 ? '' : 's'} not shown.</p>}
                  {s.evidence.length === 0 ? <p className="text-sm text-slate-400">Nothing attributed yet. Attribute evidence from a case's Evidence tab.</p> : (
                    <ul aria-label="Attributed evidence" className="divide-y divide-charcoal-700">
                      {s.evidence.map((e) => (
                        <li key={e.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-sm">
                          <span className="text-slate-100">{e.title}</span>
                          <span className="text-xs text-slate-400"><span className="font-mono text-slate-200">{e.grade ?? 'ungraded'}</span> · {fmtTime(e.graded_at ?? e.created_at).slice(0, 10)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
              </div>
              {editable && (
                <Card>
                  <h2 className="mb-2 text-sm font-semibold text-slate-200">Manage</h2>
                  <EditForm key={s.updated_at} s={s} onSaved={(d, m) => { setLatest(d); setMsg(m) }} />
                  {s.evidence_count === 0 && <div className="mt-4 border-t border-charcoal-700 pt-3"><Button variant="danger" onClick={remove}>Delete source</Button></div>}
                  {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
                </Card>
              )}
            </div>
          </div>
        )
      })()}
    </LoadState>
  )
}
