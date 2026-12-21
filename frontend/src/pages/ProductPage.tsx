import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../components/investigations/useLoad'
import { MARKINGS, POSITIONS, STATUSES, markingMeta, positionMeta } from '../components/products/productDisplay'
import { downloadText } from '../components/scenarios/scenarioUtils'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'
import type { CoordinationPosition, IntelProduct, ProductMarking } from '../types/workspace'

function MarkingBanner({ marking }: { marking: string }) {
  const m = markingMeta(marking)
  return <p className={`rounded border py-1 text-center text-xs font-bold uppercase tracking-[0.2em] ${m.tone}`}>{m.label}</p>
}

function EditForm({ p, onSaved, onCancel }: { p: IntelProduct; onSaved: (x: IntelProduct, msg: string) => void; onCancel: () => void }) {
  const judgments = useLoad(() => api.tradecraft.judgments(p.investigation_id), [p.investigation_id])
  const [f, setF] = useState({ title: p.title, bluf: p.bluf, body: p.body, marking: p.marking as ProductMarking })
  const [picked, setPicked] = useState<string[]>(p.judgments.map((j) => j.id))
  const [error, setError] = useState<string | null>(null)
  const usable = (judgments.data ?? []).filter((j) => j.status !== 'withdrawn')
  async function save(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const x = await api.products.update(p.id, { title: f.title.trim(), bluf: f.bluf.trim(), body: f.body.trim(), marking: f.marking, judgment_ids: picked })
      onSaved(x, x.version > p.version ? `Saved as version ${x.version}; coordinators have been asked again.` : 'Saved.')
    } catch (err) { setError(errorText(err, 'The product was not saved.')) }
  }
  return (
    <form onSubmit={save} aria-label="Edit product" className="space-y-2">
      {p.status === 'coordination' && <p className="text-xs text-status-warning">Saving starts version {p.version + 1}: every coordinator is asked again, and earlier answers stay on the record.</p>}
      <div className="grid gap-2 sm:grid-cols-[1fr_auto]">
        <Field label="Title"><input className={inputClass} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} maxLength={300} required /></Field>
        <Field label="Marking"><select className={inputClass} value={f.marking} onChange={(e) => setF({ ...f, marking: e.target.value as ProductMarking })}>
          {MARKINGS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select></Field>
      </div>
      <Field label="Bottom line up front"><textarea className={inputClass} rows={2} value={f.bluf} onChange={(e) => setF({ ...f, bluf: e.target.value })} maxLength={2000} /></Field>
      <Field label="Discussion"><textarea className={inputClass} rows={8} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} maxLength={20000} /></Field>
      <fieldset>
        <legend className="mb-1 text-xs font-medium text-slate-300">Key judgments from the case</legend>
        {usable.length === 0 ? <p className="text-xs text-slate-400">The case has no key judgments yet: add them on its Analysis tab.</p> : (
          <ul className="space-y-1">
            {usable.map((j) => (
              <li key={j.id}><label className="flex min-h-6 items-start gap-2 text-sm text-slate-200">
                <input type="checkbox" className="mt-1" checked={picked.includes(j.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, j.id] : picked.filter((x) => x !== j.id))} />
                <span>{j.statement} <span className="text-xs text-slate-400">({j.term}, {j.probability}%)</span></span>
              </label></li>
            ))}
          </ul>
        )}
      </fieldset>
      <div className="flex gap-2"><Button type="submit" disabled={!f.title.trim()}>Save</Button><Button variant="secondary" onClick={onCancel}>Cancel</Button></div>
      {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
    </form>
  )
}

function CoordinatePicker({ p, onDone }: { p: IntelProduct; onDone: (x: IntelProduct, msg: string) => void }) {
  const { user } = useAuth()
  const staff = useLoad(() => api.continuity.workload(), [])
  const [picked, setPicked] = useState<string[]>(p.coordination.map((c) => c.user_id))
  const [error, setError] = useState<string | null>(null)
  const people = (staff.data?.people ?? []).filter((x) => x.user_id !== user?.id && x.user_id !== p.author_user_id)
  async function send(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { const x = await api.products.coordinate(p.id, picked); onDone(x, `Sent to ${picked.length} coordinator${picked.length === 1 ? '' : 's'}.`) }
    catch (err) { setError(errorText(err, 'Not sent.')) }
  }
  return (
    <form onSubmit={send} aria-label="Send for coordination" className="space-y-2">
      <fieldset>
        <legend className="mb-1 text-xs font-medium text-slate-300">Coordinators (up to ten)</legend>
        <LoadState loading={staff.loading && !staff.data} error={staff.error}>
          <ul className="grid gap-1 sm:grid-cols-2">
            {people.map((x) => (
              <li key={x.user_id}><label className="flex min-h-6 items-center gap-2 text-sm text-slate-200">
                <input type="checkbox" checked={picked.includes(x.user_id)} disabled={!picked.includes(x.user_id) && picked.length >= 10}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, x.user_id] : picked.filter((i) => i !== x.user_id))} />{x.name}
              </label></li>
            ))}
          </ul>
        </LoadState>
      </fieldset>
      <Button type="submit" disabled={picked.length === 0}>{p.status === 'coordination' ? 'Update coordinators' : 'Send for coordination'}</Button>
      {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
    </form>
  )
}

function RespondForm({ p, onDone }: { p: IntelProduct; onDone: (x: IntelProduct, msg: string) => void }) {
  const { user } = useAuth()
  const mine = p.coordination.find((c) => c.user_id === user?.id)
  const [position, setPosition] = useState<CoordinationPosition | ''>(mine?.position ?? '')
  const [comment, setComment] = useState(mine?.comment ?? '')
  const [error, setError] = useState<string | null>(null)
  const needsComment = position === 'non_concur' || position === 'concur_with_comment'
  async function send(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try { onDone(await api.products.respond(p.id, { position: position as string, comment: comment.trim() }), 'Your answer is recorded.') }
    catch (err) { setError(errorText(err, 'Not recorded.')) }
  }
  return (
    <form onSubmit={send} aria-label="Your coordination" className="space-y-2">
      <fieldset className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-200">
        <legend className="mb-1 text-xs font-medium text-slate-300">Your position on version {p.version}</legend>
        {POSITIONS.map((x) => (
          <label key={x.key} className="flex min-h-6 items-center gap-1"><input type="radio" name="position" checked={position === x.key} onChange={() => setPosition(x.key)} />{x.label}</label>
        ))}
      </fieldset>
      <Field label={needsComment ? (position === 'non_concur' ? 'Your alternative view (required)' : 'Comment (required)') : 'Comment (optional)'}>
        <textarea className={inputClass} rows={3} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={4000} />
      </Field>
      <Button type="submit" disabled={!position || (needsComment && !comment.trim())}>{mine?.position ? 'Change answer' : 'Record answer'}</Button>
      {error && <p role="alert" className="text-sm text-status-critical">{error}</p>}
    </form>
  )
}

/** One intelligence product: the marked text, its key judgments, who coordinated and how, and dissent on the record. */
export function ProductPage() {
  const { productId = '' } = useParams<{ productId: string }>()
  const { user } = useAuth()
  const navigate = useNavigate()
  const canWrite = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const loaded = useLoad(() => api.products.get(productId), [productId])
  const [latest, setLatest] = useState<IntelProduct | null>(null)
  const p = latest && latest.id === productId ? latest : loaded.data
  const [editing, setEditing] = useState(false)
  const [withdrawing, setWithdrawing] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const done = (x: IntelProduct, msg: string) => { setLatest(x); setStatus(msg); setEditing(false); setError(null) }
  const act = async (fn: () => Promise<IntelProduct>, msg: string, fail: string) => {
    setError(null)
    try { done(await fn(), msg) } catch (err) { setError(errorText(err, fail)) }
  }
  async function download() {
    setError(null)
    try { const { text, filename } = await api.products.exportMarkdown(productId); downloadText(filename, text, 'text/markdown') }
    catch (err) { setError(errorText(err, 'The download failed.')) }
  }
  async function remove() {
    if (!p || !window.confirm(`Delete the draft “${p.title}”?`)) return
    try { await api.products.remove(p.id); navigate('/products') } catch (err) { setError(errorText(err, 'Not deleted.')) }
  }
  async function withdraw(e: FormEvent) {
    e.preventDefault()
    await act(() => api.products.withdraw(productId, reason.trim()), 'Withdrawn.', 'Not withdrawn.')
    setWithdrawing(false); setReason('')
  }

  const st = p ? STATUSES[p.status] : null
  const isCoordinator = !!p && !!user && p.coordination.some((c) => c.user_id === user.id)
  const live = p?.status === 'draft' || p?.status === 'coordination'

  return (
    <div>
      <PageHeader title={p?.title ?? 'Product'} description={p ? <>From <Link to={`/investigations/${p.investigation_id}`} className="text-accent-400 hover:underline">{p.investigation_title}</Link>{p.author_name ? `, by ${p.author_name}` : ''}</> : undefined}
        actions={<Link to="/products" className="text-sm text-accent-400 hover:underline">All products</Link>} />
      <p role="status" className="sr-only">{status}</p>
      {error && <p role="alert" className="mb-3 text-sm text-status-critical">{error}</p>}
      <LoadState loading={loaded.loading && !p} error={loaded.error}>
        {p && st && (
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <Card>
              <MarkingBanner marking={p.marking} />
              <div className="my-3 flex flex-wrap items-center gap-2 text-xs">
                <span className={`rounded border px-1.5 py-0.5 ${st.tone}`}>{st.label}</span>
                <span className="text-slate-400">Version {p.version}</span>
                {p.published_at && <span className="text-slate-400">Published {fmtTime(p.published_at).slice(0, 16)}{p.published_by_name ? ` by ${p.published_by_name}` : ''}</span>}
              </div>
              {editing ? <EditForm p={p} onSaved={done} onCancel={() => setEditing(false)} /> : (
                <article className="space-y-4">
                  {p.status === 'withdrawn' && <p className="rounded border border-status-critical/50 p-2 text-sm font-semibold text-status-critical">Withdrawn: do not rely on this product.</p>}
                  <section aria-labelledby="bluf-h">
                    <h2 id="bluf-h" className="text-xs font-semibold uppercase tracking-wide text-slate-400">Bottom line</h2>
                    <p className="mt-1 text-base text-slate-100">{p.bluf || <span className="text-slate-400">Not written yet.</span>}</p>
                  </section>
                  {p.judgments.length > 0 && (
                    <section aria-labelledby="kj-h">
                      <h2 id="kj-h" className="text-xs font-semibold uppercase tracking-wide text-slate-400">Key judgments</h2>
                      <ol className="mt-1 space-y-1.5">
                        {p.judgments.map((j) => (
                          <li key={j.id} className="flex gap-3 text-sm text-slate-100">
                            <span className="w-12 shrink-0 text-right font-mono font-semibold text-accent-400">{j.probability}%</span>
                            <span>{j.statement} <span className="text-xs text-slate-400">({j.term}; {j.confidence} confidence{j.status === 'resolved' ? `; resolved ${j.outcome ? 'true' : 'false'}` : ''})</span></span>
                          </li>
                        ))}
                      </ol>
                    </section>
                  )}
                  {p.body && (
                    <section aria-labelledby="disc-h">
                      <h2 id="disc-h" className="text-xs font-semibold uppercase tracking-wide text-slate-400">Discussion</h2>
                      <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-200">{p.body}</p>
                    </section>
                  )}
                  {p.alternative_views.length > 0 && (
                    <section aria-labelledby="alt-h" className="rounded border-l-4 border-status-critical bg-status-critical/5 p-3">
                      <h2 id="alt-h" className="text-xs font-semibold uppercase tracking-wide text-status-critical">Alternative views</h2>
                      {p.alternative_views.map((v, i) => (
                        <div key={i} className="mt-2 text-sm"><p className="font-semibold text-slate-100">{v.name} does not concur:</p><p className="whitespace-pre-wrap text-slate-200">{v.comment}</p></div>
                      ))}
                    </section>
                  )}
                </article>
              )}
              <div className="mt-4"><MarkingBanner marking={p.marking} /></div>
            </Card>
            <div className="space-y-4">
              <Card>
                <h2 className="mb-2 text-sm font-semibold text-slate-200">Coordination</h2>
                {p.coordination.length === 0 ? <p className="text-sm text-slate-300">Not yet sent for coordination.</p> : (
                  <ul aria-label="Coordinators" className="space-y-2">
                    {p.coordination.map((c) => {
                      const m = positionMeta(c.position)
                      return (
                        <li key={c.user_id} className="text-sm">
                          <div className="flex flex-wrap items-baseline justify-between gap-2"><span className="text-slate-100">{c.name}</span><span className={`text-xs font-semibold ${m.tone}`}>{m.label}</span></div>
                          {c.comment && c.position !== 'non_concur' && <p className="border-l-2 border-charcoal-600 pl-2 text-xs text-slate-300">{c.comment}</p>}
                        </li>
                      )
                    })}
                  </ul>
                )}
                {p.earlier_answers > 0 && <p className="mt-2 text-xs text-slate-400">{p.earlier_answers} answer{p.earlier_answers === 1 ? '' : 's'} to earlier versions kept on the record.</p>}
                {p.status === 'coordination' && !p.ready_to_publish && <p className="mt-2 text-xs text-status-warning">Waiting for {p.coordination.filter((c) => !c.position).length} answer(s) before it can be published.</p>}
                {canWrite && isCoordinator && p.status === 'coordination' && <div className="mt-3 border-t border-charcoal-700 pt-3"><RespondForm key={p.version} p={p} onDone={done} /></div>}
                {canWrite && live && !editing && <div className="mt-3 border-t border-charcoal-700 pt-3"><CoordinatePicker key={`${p.status}-${p.version}`} p={p} onDone={done} /></div>}
              </Card>
              <Card>
                <h2 className="mb-2 text-sm font-semibold text-slate-200">Actions</h2>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" onClick={download}>Download Markdown</Button>
                  {canWrite && live && !editing && <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}
                  {canWrite && p.status === 'coordination' && <Button onClick={() => act(() => api.products.publish(p.id), 'Published.', 'Not published.')} disabled={!p.ready_to_publish}>Publish</Button>}
                  {canWrite && p.status === 'draft' && <Button variant="danger" onClick={remove}>Delete draft</Button>}
                  {canWrite && p.status === 'published' && !withdrawing && <Button variant="danger" onClick={() => setWithdrawing(true)}>Withdraw</Button>}
                </div>
                {withdrawing && (
                  <form onSubmit={withdraw} aria-label="Withdraw product" className="mt-3 space-y-2">
                    <Field label="Why is it withdrawn?"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} required /></Field>
                    <div className="flex gap-2"><Button type="submit" variant="danger" disabled={!reason.trim()}>Withdraw</Button><Button variant="secondary" onClick={() => setWithdrawing(false)}>Cancel</Button></div>
                  </form>
                )}
              </Card>
            </div>
          </div>
        )}
      </LoadState>
    </div>
  )
}
