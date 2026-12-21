import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../components/investigations/useLoad'
import { MARKINGS, STATUSES, markingMeta } from '../components/products/productDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'
import type { IntelProduct, ProductStatus } from '../types/workspace'

const FILTERS: { key: '' | ProductStatus; label: string }[] = [
  { key: '', label: 'All' }, { key: 'draft', label: 'Drafts' }, { key: 'coordination', label: 'In coordination' },
  { key: 'published', label: 'Published' }, { key: 'withdrawn', label: 'Withdrawn' },
]

function ProductRow({ p }: { p: IntelProduct }) {
  const st = STATUSES[p.status]
  const mk = markingMeta(p.marking)
  const answered = p.coordination.filter((c) => c.position).length
  const dissent = p.alternative_views.length
  return (
    <li className={`rounded-lg border bg-charcoal-800/60 p-4 ${p.awaiting_me ? 'border-status-warning/60' : 'border-charcoal-600/60'}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded border px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${mk.tone}`}>{mk.label}</span>
        <Link to={`/products/${p.id}`} className="text-base font-semibold text-accent-400 hover:underline">{p.title}</Link>
        <span className={`rounded border px-1.5 py-0.5 text-[11px] ${st.tone}`}>{st.label}</span>
        <span className="text-xs text-slate-400">v{p.version}</span>
        {p.awaiting_me && <span className="text-xs font-semibold text-status-warning">Waiting for your answer</span>}
      </div>
      {p.bluf && <p className="mt-1 text-sm text-slate-200">{p.bluf}</p>}
      <p className="mt-1 text-xs text-slate-400">
        From <Link to={`/investigations/${p.investigation_id}`} className="text-accent-400 hover:underline">{p.investigation_title}</Link>
        {p.author_name ? ` · by ${p.author_name}` : ''} · {p.judgments.length} key judgment{p.judgments.length === 1 ? '' : 's'}
        {p.coordination.length > 0 && ` · ${answered} of ${p.coordination.length} coordinator${p.coordination.length === 1 ? '' : 's'} answered`}
        {dissent > 0 && <span className="text-status-critical"> · {dissent} alternative view{dissent === 1 ? '' : 's'}</span>}
        {' · '}{p.published_at ? `published ${fmtTime(p.published_at).slice(0, 10)}` : `updated ${fmtTime(p.updated_at).slice(0, 10)}`}
      </p>
    </li>
  )
}

/** Finished intelligence products: drafted from a case, coordinated with colleagues who may dissent on the
 *  record, published under a handling marking, and withdrawn with a reason when overtaken. */
export function ProductsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const editable = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const [filter, setFilter] = useState<'' | ProductStatus>('')
  const list = useLoad(() => api.products.list({ status: filter || undefined }), [filter])
  const cases = useLoad(() => (editable ? api.workspace.list({ pageSize: 50, sortBy: 'updated_at', sortDir: 'desc' }) : Promise.resolve(null)), [editable])
  const [f, setF] = useState({ case: '', title: '', marking: 'internal' })
  const [error, setError] = useState<string | null>(null)
  const items = list.data ?? []
  const waiting = items.filter((p) => p.awaiting_me).length

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const p = await api.products.create({ investigation_id: f.case, title: f.title.trim(), marking: f.marking })
      navigate(`/products/${p.id}`)
    } catch (err) { setError(errorText(err, 'The product was not created.')) }
  }

  return (
    <div>
      <PageHeader title="Intelligence products" description="Assessments written from a case, coordinated with colleagues before release. A colleague who does not concur says why, and that alternative view travels with the product." />
      {waiting > 0 && <p className="mb-3 text-sm text-status-warning">{waiting} product{waiting === 1 ? ' is' : 's are'} waiting for your coordination.</p>}
      <div role="group" aria-label="Show" className="mb-3 flex flex-wrap gap-1">
        {FILTERS.map((x) => (
          <button key={x.key} type="button" aria-pressed={filter === x.key} onClick={() => setFilter(x.key)}
            className={`min-h-8 rounded-md border px-3 text-xs ${filter === x.key ? 'border-accent-500 bg-accent-600 text-white' : 'border-charcoal-600 text-slate-300 hover:bg-charcoal-700'}`}>{x.label}</button>
        ))}
      </div>
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0
          ? <Card><p className="text-sm text-slate-300">{filter ? 'No products with this status.' : 'No products yet. Draft one from a case below, then send it for coordination.'}</p></Card>
          : <ul aria-label="Products" className="space-y-3">{items.map((p) => <ProductRow key={p.id} p={p} />)}</ul>}
      </LoadState>
      {editable && (
        <Card className="mt-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Draft a product</h2>
          <form onSubmit={create} aria-label="Draft a product" className="grid gap-2 sm:grid-cols-2 lg:grid-cols-[1fr_1.5fr_auto_auto] lg:items-end">
            <Field label="From case"><select className={inputClass} value={f.case} onChange={(e) => setF({ ...f, case: e.target.value })} required>
              <option value="">Choose a case</option>{(cases.data?.items ?? []).map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
            </select></Field>
            <Field label="Title"><input className={inputClass} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} maxLength={300} required /></Field>
            <Field label="Marking"><select className={inputClass} value={f.marking} onChange={(e) => setF({ ...f, marking: e.target.value })}>
              {MARKINGS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
            </select></Field>
            <Button type="submit" disabled={!f.case || !f.title.trim()}>Create draft</Button>
          </form>
          {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
        </Card>
      )}
    </div>
  )
}
