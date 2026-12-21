import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { HealthRing } from '../components/continuity/HealthRing'
import { GRADE_LABEL } from '../components/continuity/healthDisplay'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, useLoad } from '../components/investigations/useLoad'
import { Button, Card, Field, PageHeader, StatusPill, inputClass } from '../components/ui/Primitives'
import type { CaseComparison, ComparedCase, WorkspaceInvestigation } from '../types/workspace'

function idsFrom(raw: string | null): string[] {
  return [...new Set((raw ?? '').split(',').map((s) => s.trim()).filter(Boolean))].slice(0, 3)
}

function Chips({ items, shared, empty = 'None' }: { items: string[]; shared: Set<string>; empty?: string }) {
  if (items.length === 0) return <span className="text-slate-500">{empty}</span>
  return (
    <ul className="flex flex-wrap gap-1">
      {items.map((t) => (
        <li key={t} className={`rounded-full border px-2 py-0.5 text-xs ${shared.has(t) ? 'border-accent-500 bg-accent-500/15 text-slate-100' : 'border-charcoal-600 text-slate-300'}`}>
          {t}{shared.has(t) && <span className="sr-only"> (shared)</span>}
        </li>
      ))}
    </ul>
  )
}

function Picker({ ids, onChange }: { ids: string[]; onChange: (ids: string[]) => void }) {
  const [q, setQ] = useState('')
  const [found, setFound] = useState<WorkspaceInvestigation[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  async function search(e: FormEvent) {
    e.preventDefault(); setError(null)
    try { setFound((await api.workspace.list({ q: q.trim() || undefined, pageSize: 12, sortBy: 'updated_at', sortDir: 'desc' })).items) } catch (err) { setError(errorText(err, 'Search failed.')) }
  }
  return (
    <Card className="mb-4">
      <form onSubmit={search} aria-label="Find cases to compare" className="flex flex-wrap items-end gap-2">
        <div className="min-w-[12rem] flex-1"><Field label="Find cases to compare (two or three)"><input className={inputClass} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title or description" /></Field></div>
        <Button type="submit" variant="secondary">Search</Button>
      </form>
      {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
      {found && (
        <ul aria-label="Search results" className="mt-3 flex flex-wrap gap-2">
          {found.length === 0 && <li className="text-sm text-slate-400">No cases match.</li>}
          {found.map((c) => {
            const on = ids.includes(c.id)
            return (
              <li key={c.id}>
                <button type="button" aria-pressed={on} disabled={!on && ids.length >= 3}
                  className={`rounded-full border px-3 py-1 text-xs disabled:opacity-50 ${on ? 'border-accent-500 bg-accent-500/15 text-slate-100' : 'border-charcoal-600 text-slate-200 hover:border-accent-500'}`}
                  onClick={() => onChange(on ? ids.filter((i) => i !== c.id) : [...ids, c.id])}>{c.title}</button>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

function Row({ label, cases, render }: { label: string; cases: ComparedCase[]; render: (c: ComparedCase) => ReactNode }) {
  return (
    <tr className="border-t border-charcoal-700 align-top">
      <th scope="row" className="min-w-[8rem] py-2 pr-3 text-left text-xs font-medium text-slate-400">{label}</th>
      {cases.map((c) => <td key={c.id} className="min-w-[14rem] py-2 pr-3 text-sm text-slate-200">{render(c)}</td>)}
    </tr>
  )
}

function Comparison({ data }: { data: CaseComparison }) {
  const s = data.shared
  const sharedTags = new Set(s.tags)
  const sharedEv = new Set(s.evidence.map((e) => e.title))
  const sharedPeople = new Set(s.people.map((p) => p.name))
  const sharedReq = new Set(s.requirements.map((r) => r.code))
  const overlap = s.tags.length + s.evidence.length + s.records.length + s.people.length + s.requirements.length
  return (
    <>
      <Card className="mb-4">
        <h2 className="mb-2 text-sm font-semibold text-slate-200">What these cases share</h2>
        {overlap === 0 ? <p className="text-sm text-slate-300">Nothing in common: no shared tags, evidence, records, people or requirements.</p> : (
          <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-5">
            {([
              ['Tags', s.tags],
              ['Evidence', s.evidence.map((e) => e.title)],
              ['Linked records', s.records.map((r) => `${r.record_type} ${r.record_id.slice(0, 8)}`)],
              ['People', s.people.map((p) => p.name)],
              ['Requirements', s.requirements.map((r) => r.code)],
            ] as [string, string[]][]).map(([k, v]) => (
              <div key={k}><dt className="text-xs text-slate-400">{k} <span className="font-mono text-slate-200">{v.length}</span></dt><dd className="mt-1 text-slate-200">{v.length ? v.join(', ') : '—'}</dd></div>
            ))}
          </dl>
        )}
      </Card>
      <Card>
        <div className="relative overflow-x-auto" role="region" aria-label="Side-by-side comparison" tabIndex={0}>
          <table className="w-full border-collapse">
            <caption className="sr-only">Cases compared side by side; shared items are highlighted.</caption>
            <thead>
              <tr>
                <td />
                {data.cases.map((c) => (
                  <th key={c.id} scope="col" className="pb-2 pr-3 text-left align-bottom">
                    <Link to={`/investigations/${c.id}`} className="text-base font-semibold text-accent-400 hover:underline">{c.title}</Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <Row label="Health" cases={data.cases} render={(c) => (
                <div className="flex items-center gap-2"><HealthRing score={c.health_score} grade={c.health_grade} size={44} />
                  <span>{c.health_score ?? '–'}/100 {c.health_grade ? GRADE_LABEL[c.health_grade] : ''}{c.idle_days != null ? ` · idle ${c.idle_days}d` : ''}</span></div>
              )} />
              <Row label="Status" cases={data.cases} render={(c) => <span className="flex flex-wrap items-center gap-2"><StatusPill status={c.status} /><span className="capitalize">{c.priority} priority</span></span>} />
              <Row label="Owner" cases={data.cases} render={(c) => c.assignee_name ?? <span className="text-slate-500">Unassigned</span>} />
              <Row label="Due" cases={data.cases} render={(c) => c.due_date ?? <span className="text-slate-500">No due date</span>} />
              <Row label="Opened" cases={data.cases} render={(c) => c.created_at.slice(0, 10)} />
              <Row label="Tags" cases={data.cases} render={(c) => <Chips items={c.tags} shared={sharedTags} />} />
              <Row label="Evidence" cases={data.cases} render={(c) => (
                <Chips items={c.evidence.map((e) => e.title)} shared={sharedEv} empty="No evidence" />
              )} />
              <Row label="Graded evidence" cases={data.cases} render={(c) => {
                const g = c.evidence.filter((e) => e.grade)
                return g.length ? g.map((e) => `${e.grade}`).join(' ') : <span className="text-slate-500">None graded</span>
              }} />
              <Row label="Linked records" cases={data.cases} render={(c) => c.record_count} />
              <Row label="Hypotheses" cases={data.cases} render={(c) => c.hypotheses === 0 ? <span className="text-slate-500">None</span> : <>{c.hypotheses}{c.leading_hypothesis && <span className="block text-xs text-slate-400">Leading: {c.leading_hypothesis}</span>}</>} />
              <Row label="Requirements" cases={data.cases} render={(c) => <Chips items={c.requirements.map((r) => r.code)} shared={sharedReq} />} />
              <Row label="People" cases={data.cases} render={(c) => <Chips items={c.people.map((p) => p.name)} shared={sharedPeople} />} />
            </tbody>
          </table>
        </div>
      </Card>
    </>
  )
}

/** Two or three cases side by side, with what they have in common pulled to the top. */
export function CompareInvestigationsPage() {
  const [params, setParams] = useSearchParams()
  const ids = idsFrom(params.get('ids'))
  const key = ids.join(',')
  const data = useLoad(() => (ids.length >= 2 ? api.intel.compare(ids) : Promise.resolve(null)), [key])
  const setIds = (next: string[]) => setParams(next.length ? { ids: next.join(',') } : {}, { replace: true })
  const titles = data.data?.cases ?? []
  return (
    <div>
      <PageHeader title="Compare investigations" description={<><Link to="/investigations" className="text-accent-400 hover:underline">Investigations</Link> / side by side, with shared tags, evidence, records, people and requirements.</>} />
      <Picker ids={ids} onChange={setIds} />
      {ids.length > 0 && (
        <ul aria-label="Selected cases" className="mb-4 flex flex-wrap gap-2">
          {ids.map((id) => {
            const t = titles.find((c) => c.id === id)?.title ?? id.slice(0, 8)
            return <li key={id} className="flex items-center gap-1 rounded-full border border-accent-500 px-3 py-1 text-xs text-slate-100">{t}
              <button type="button" aria-label={`Remove ${t} from the comparison`} className="min-h-6 px-1 text-slate-300 hover:text-status-critical" onClick={() => setIds(ids.filter((i) => i !== id))}>×</button></li>
          })}
        </ul>
      )}
      {ids.length < 2 ? <Card><p className="text-sm text-slate-300">Pick two or three cases to compare. You can also tick them on the Investigations list and choose Compare.</p></Card> : (
        <LoadState loading={data.loading && !data.data} error={data.error}>
          {data.data && <Comparison data={data.data} />}
        </LoadState>
      )}
    </div>
  )
}
