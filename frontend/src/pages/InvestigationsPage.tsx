import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { InvestigationTemplate, WorkspaceInvestigation } from '../types/workspace'
import { useAuth } from '../context/auth'
import { DataTable, Pagination } from '../components/tables/DataTable'
import { BulkActions } from '../components/investigations/BulkActions'
import { DueBadge } from '../components/investigations/DueBadge'
import { SavedViews } from '../components/investigations/SavedViews'
import { LoadState } from '../components/investigations/InvestigationBits'
import { fmtTime, useLoad, errorText } from '../components/investigations/useLoad'
import { Button, Card, EmptyState, ErrorState, Field, PageHeader, StatTile, StatusPill, inputClass } from '../components/ui/Primitives'

const STATUSES = ['draft', 'open', 'active', 'pending_review', 'closed', 'archived']
const PRIORITIES = ['low', 'normal', 'high', 'urgent']
// The address parameters a saved view keeps (the page number is not one of them).
const VIEW_KEYS = ['q', 'status', 'priority', 'show', 'sort'] as const

const SORTS = [
  { key: 'created_at:desc', label: 'Newest' },
  { key: 'updated_at:desc', label: 'Recently updated' },
  { key: 'title:asc', label: 'Title A-Z' },
  { key: 'priority:desc', label: 'Priority' },
  { key: 'due_date:asc', label: 'Due soonest' },
]
const SCOPES = [
  { key: '', label: 'Everything visible to you' },
  { key: 'assigned', label: 'Assigned to me' },
  { key: 'reviewing', label: 'I review' },
  { key: 'following', label: 'I follow' },
]

/** "Adds tags a, b, a purpose and these tasks:" with only the parts the template has. */
function templateSummary(t: InvestigationTemplate): string {
  const parts = [t.tags.length ? `tags ${t.tags.join(', ')}` : '', t.purpose ? 'a purpose' : '', t.tasks.length ? 'these tasks:' : ''].filter(Boolean)
  if (parts.length === 0) return 'Sets the priority only.'
  const last = parts.pop()
  return `Adds ${parts.length ? `${parts.join(', ')} and ${last}` : last}${last?.endsWith(':') ? '' : '.'}`
}

export function InvestigationsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  // Filters live in the address (?show=following&sort=due_date:asc), so a view can be bookmarked or
  // shared and survives reload and Back. Unknown values fall back to the defaults.
  const [params, setParams] = useSearchParams()
  const pick = (key: string, allowed: readonly string[]) => {
    const v = params.get(key) ?? ''
    return allowed.includes(v) ? v : ''
  }
  const q = params.get('q') ?? ''
  const status = pick('status', STATUSES)
  const priority = pick('priority', PRIORITIES)
  const scope = pick('show', SCOPES.map((s) => s.key))
  const sort = pick('sort', SORTS.map((s) => s.key)) || SORTS[0].key
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1)
  const setFilters = (changes: Record<string, string | number>) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev)
      for (const [key, value] of Object.entries(changes)) {
        const text = String(value)
        const isDefault = text === '' || (key === 'page' && text === '1') || (key === 'sort' && text === SORTS[0].key)
        if (isDefault) next.delete(key)
        else next.set(key, text)
      }
      return next
    }, { replace: true })
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ title: '', description: '', priority: 'normal', tags: '', restricted: false, draft: false, due: '', template: '' })
  const [formError, setFormError] = useState<string | null>(null)
  const [selected, setSelected] = useState<string[]>([])

  const canManage = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const [sortBy, sortDir] = sort.split(':')
  const list = useLoad(
    () => api.workspace.list({
      page, status: status || undefined, priority: priority || undefined, q: q || undefined, sortBy, sortDir,
      assignedUserId: scope === 'assigned' ? user?.id : undefined,
      reviewerUserId: scope === 'reviewing' ? user?.id : undefined,
      followedByMe: scope === 'following',
    }),
    [page, status, priority, q, sort, scope, user?.id],
  )
  // Selection is per page: ids from other pages or filters are dropped rather than acted on unseen.
  const pageIds = list.data?.items.map((i) => i.id) ?? []
  const idsKey = pageIds.join(',')
  const progress = useLoad(() => (idsKey ? api.workspace.taskProgress(idsKey.split(',')) : Promise.resolve({})), [idsKey])
  const policy = useLoad(() => (showForm ? api.workspace.casePolicy() : Promise.resolve(null)), [showForm])
  const defaultDays = policy.data?.due_days?.[form.priority as 'low' | 'normal' | 'high' | 'urgent'] ?? null
  const [exportNote, setExportNote] = useState<string | null>(null)

  async function exportCsv() {
    setExportNote(null)
    const search = new URLSearchParams({ sort_by: sortBy, sort_dir: sortDir })
    if (status) search.set('status', status)
    if (priority) search.set('priority', priority)
    if (q) search.set('q', q)
    if (scope === 'assigned' && user) search.set('assigned_user_id', user.id)
    if (scope === 'reviewing' && user) search.set('reviewer_user_id', user.id)
    if (scope === 'following') search.set('followed_by_me', 'true')
    try {
      const { truncated } = await api.workspace.exportListCsv(search.toString())
      setExportNote(truncated ? 'Downloaded the first 5,000 matching investigations; narrow the filters for the rest.' : 'Downloaded investigations.csv.')
    } catch (err) {
      setExportNote(errorText(err, 'Export failed.'))
    }
  }
  const pageSelected = selected.filter((id) => pageIds.includes(id))
  const summary = useLoad(() => api.workspace.dashboard(), [])
  // Loaded only once the form is opened.
  const templates = useLoad(() => (showForm ? api.workspace.templates() : Promise.resolve([])), [showForm])
  const chosen = templates.data?.find((t) => t.key === form.template)

  async function handleCreate(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    try {
      const created = await api.workspace.create({
        title: form.title, description: form.description || undefined, priority: form.priority,
        tags: form.tags.split(',').map((t) => t.trim()).filter(Boolean), is_restricted: form.restricted, initial_status: form.draft ? 'draft' : 'open',
        due_date: form.due || undefined,
        template: form.template || undefined,
      })
      navigate(`/investigations/${created.id}`)
    } catch (err) {
      setFormError(errorText(err, 'Could not create investigation.'))
    }
  }

  return (
    <div>
      <PageHeader
        title="Investigations"
        description="Case workspace: link records, register evidence, review timelines and record findings for human review."
        actions={canManage && <Button onClick={() => setShowForm((s) => !s)}>{showForm ? 'Cancel' : 'New investigation'}</Button>}
      />

      <LoadState loading={summary.loading} error={summary.error}>
        {summary.data && (
          <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <StatTile label="Visible to you" value={summary.data.total} />
            <StatTile label="Open" value={summary.data.by_status.open ?? 0} />
            <StatTile label="Under review" value={summary.data.by_status.pending_review ?? 0} />
            <StatTile label="Open review questions" value={summary.data.open_review_questions} hint={`${summary.data.review_questions_assigned_to_me} assigned to you`} />
            <StatTile label="High / urgent (not closed)" value={(summary.data.open_by_priority.high ?? 0) + (summary.data.open_by_priority.urgent ?? 0)} />
          </div>
        )}
      </LoadState>

      {showForm && (
        <Card className="mb-5 max-w-lg">
          <form onSubmit={handleCreate} className="space-y-3">
            <Field label="Start from">
              <select
                className={inputClass}
                value={form.template}
                onChange={(e) => {
                  const t = templates.data?.find((x) => x.key === e.target.value)
                  setForm({ ...form, template: e.target.value, priority: t ? t.priority : form.priority })
                }}
              >
                <option value="">Blank investigation</option>
                {(['organization', 'built_in'] as const).map((source) => {
                  const group = (templates.data ?? []).filter((t) => t.source === source)
                  return group.length > 0 && (
                    <optgroup key={source} label={source === 'organization' ? 'Your organization' : 'Built-in'}>
                      {group.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
                    </optgroup>
                  )
                })}
              </select>
            </Field>
            {chosen && (
              <div className="rounded-md border border-charcoal-600 bg-charcoal-900/40 px-3 py-2 text-xs text-slate-400">
                <p className="text-slate-300">{chosen.description}</p>
                <p className="mt-1">{templateSummary(chosen)}</p>
                {chosen.tasks.length > 0 && <ul aria-label="Starter tasks" className="mt-1 list-disc pl-4">{chosen.tasks.map((t) => <li key={t}>{t}</li>)}</ul>}
              </div>
            )}
            <Field label="Title"><input className={inputClass} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required maxLength={300} /></Field>
            <Field label="Description"><textarea className={inputClass} rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} maxLength={4000} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Priority"><select className={inputClass} value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>{['low', 'normal', 'high', 'urgent'].map((p) => <option key={p}>{p}</option>)}</select></Field>
              <Field label="Tags (comma separated)"><input className={inputClass} value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} /></Field>
            </div>
            <Field label="Due date (optional)"><input type="date" className={inputClass} value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} min="2000-01-01" max="2100-12-31" /></Field>
            {!form.due && defaultDays !== null && (
              <p className="-mt-2 text-xs text-slate-400">Left empty, your organization’s policy makes a {form.priority} case due in {defaultDays} {defaultDays === 1 ? 'day' : 'days'}.</p>
            )}
            <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={form.restricted} onChange={(e) => setForm({ ...form, restricted: e.target.checked })} /> Restrict to owner, members and administrators</label>
            <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={form.draft} onChange={(e) => setForm({ ...form, draft: e.target.checked })} /> Start as draft</label>
            {formError && <ErrorState message={formError} />}
            <Button type="submit">Create</Button>
          </form>
        </Card>
      )}

      <Card className="mb-4">
        <SavedViews page="investigations" path="/investigations" search={params.toString()} keys={VIEW_KEYS} />
        <div className="grid gap-3 md:grid-cols-5">
          <Field label="Show"><select className={inputClass} value={scope} onChange={(e) => setFilters({ show: e.target.value, page: 1 })}>{SCOPES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></Field>
          <Field label="Search"><input className={inputClass} value={q} onChange={(e) => setFilters({ q: e.target.value, page: 1 })} placeholder="Title or description" /></Field>
          <Field label="Status"><select className={inputClass} value={status} onChange={(e) => setFilters({ status: e.target.value, page: 1 })}><option value="">Active (hides archived)</option>{STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}</select></Field>
          <Field label="Priority"><select className={inputClass} value={priority} onChange={(e) => setFilters({ priority: e.target.value, page: 1 })}><option value="">Any</option>{PRIORITIES.map((p) => <option key={p}>{p}</option>)}</select></Field>
          <Field label="Sort"><select className={inputClass} value={sort} onChange={(e) => setFilters({ sort: e.target.value, page: 1 })}>
            {SORTS.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
          </select></Field>
        </div>
        {canManage && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button variant="secondary" onClick={exportCsv}>Export CSV</Button>
            <span role="status" className="text-xs text-slate-400">{exportNote ?? ''}</span>
          </div>
        )}
      </Card>

      <LoadState loading={list.loading && !list.data} error={list.error}>
        {list.data && list.data.items.length === 0 && (
          <EmptyState message={scope === 'following' && !q && !status && !priority ? 'You follow no investigation yet. Open one and choose Follow.' : 'No investigations match these filters.'} />
        )}
        {list.data && list.data.items.length > 0 && (
          <>
            {canManage && (
              <>
                <label className="mb-2 flex items-center gap-2 text-sm text-slate-300">
                  <input
                    type="checkbox"
                    checked={pageSelected.length === pageIds.length}
                    onChange={(e) => setSelected(e.target.checked ? pageIds : [])}
                  />
                  Select all on this page
                </label>
                <BulkActions selected={pageSelected} onClear={() => setSelected([])} onDone={() => { setSelected([]); list.reload() }} />
                {pageSelected.length >= 2 && pageSelected.length <= 3 && (
                  <p className="mb-2 text-sm"><Link to={`/investigations/compare?ids=${pageSelected.join(',')}`} className="text-accent-400 hover:underline">Compare the {pageSelected.length} selected cases side by side</Link></p>
                )}
              </>
            )}
            <DataTable
              rows={list.data.items}
              onRowClick={(row) => navigate(`/investigations/${row.id}`)}
              columns={[
                ...(canManage ? [{
                  header: 'Select',
                  render: (r: WorkspaceInvestigation) => (
                    <input
                      type="checkbox"
                      aria-label={`Select ${r.title}`}
                      checked={selected.includes(r.id)}
                      onClick={(e) => e.stopPropagation()}
                      onChange={(e) => setSelected((cur) => (e.target.checked ? [...cur, r.id] : cur.filter((x) => x !== r.id)))}
                    />
                  ),
                }] : []),
                {
                  header: 'Title',
                  render: (r) => <Link to={`/investigations/${r.id}`} onClick={(e) => e.stopPropagation()} className="text-slate-100 hover:text-accent-400 hover:underline">{r.title}</Link>,
                },
                { header: 'Status', render: (r) => <StatusPill status={r.status} /> },
                { header: 'Priority', render: (r) => <StatusPill status={r.priority} /> },
                { header: 'Due', render: (r) => (r.due_date ? <DueBadge due={r.due_date} status={r.status} /> : '--') },
                {
                  header: 'Tasks',
                  render: (r) => {
                    const p = (progress.data as Record<string, { open: number; done: number }> | null)?.[r.id]
                    if (!p || p.open + p.done === 0) return '--'
                    const total = p.open + p.done
                    return (
                      <span className="flex items-center gap-2 whitespace-nowrap">
                        <span aria-hidden="true" className="h-1.5 w-12 overflow-hidden rounded-full bg-charcoal-700">
                          <span className="block h-full rounded-full bg-accent-500" style={{ width: `${Math.round((p.done / total) * 100)}%` }} />
                        </span>
                        {p.done} of {total} done
                      </span>
                    )
                  },
                },
                { header: 'Tags', render: (r) => r.tags.join(', ') || '--' },
                { header: 'Access', render: (r) => (r.is_restricted ? 'restricted' : 'org') },
                { header: 'Updated', render: (r) => fmtTime(r.updated_at) },
              ]}
            />
            <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPageChange={(n) => setFilters({ page: n })} />
          </>
        )}
      </LoadState>

      {summary.data && summary.data.recent_activity.length > 0 && (
        <Card className="mt-5">
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Recent activity</h2>
          <ul className="space-y-1 text-sm">{summary.data.recent_activity.map((a) => (
            <li key={a.id}><button className="text-accent-400 hover:underline" onClick={() => navigate(`/investigations/${a.id}`)}>{a.title}</button> <span className="text-xs text-slate-500">{a.status} · updated {fmtTime(a.updated_at)}</span></li>
          ))}</ul>
        </Card>
      )}
    </div>
  )
}
