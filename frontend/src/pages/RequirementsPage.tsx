import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, useLoad } from '../components/investigations/useLoad'
import { REQUIREMENT_STATUSES, requirementStatusLabel } from '../components/intel/warningDisplay'
import { Button, Card, Field, PageHeader, StatusPill, inputClass } from '../components/ui/Primitives'
import type { IntelRequirement, RequirementStatus, WorkspaceInvestigation } from '../types/workspace'

const STATUS_TONE: Record<RequirementStatus, string> = {
  open: 'border-accent-500/60 text-accent-400',
  partially_answered: 'border-status-warning/60 text-status-warning',
  answered: 'border-status-good/60 text-status-good',
  closed: 'border-charcoal-600 text-slate-400',
}

function RequirementCard({ r, editable, onSaved }: { r: IntelRequirement; editable: boolean; onSaved: (msg: string) => void }) {
  const [editing, setEditing] = useState(false)
  const [status, setStatus] = useState<RequirementStatus>(r.status)
  const [answer, setAnswer] = useState(r.answer)
  const [priority, setPriority] = useState(r.priority)
  const [ltiov, setLtiov] = useState(r.ltiov ?? '')
  const [search, setSearch] = useState('')
  const [found, setFound] = useState<WorkspaceInvestigation[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function act(fn: () => Promise<unknown>, msg: string) {
    setError(null)
    try { await fn(); onSaved(msg); return true } catch (err) { setError(errorText(err, 'The change was not saved.')); return false }
  }
  async function save(e: FormEvent) {
    e.preventDefault()
    if (await act(() => api.intel.updateRequirement(r.id, { status, answer: answer.trim(), priority, ltiov: ltiov || null }), `${r.code} saved.`)) setEditing(false)
  }
  async function find(e: FormEvent) {
    e.preventDefault()
    try {
      const page = await api.workspace.list({ q: search.trim() || undefined, pageSize: 10, sortBy: 'updated_at', sortDir: 'desc' })
      setFound(page.items.filter((i) => !r.cases.some((c) => c.id === i.id)))
    } catch (err) { setError(errorText(err, 'Search failed.')) }
  }

  return (
    <li className={`rounded-lg border bg-charcoal-800/60 p-4 ${r.overdue ? 'border-status-critical/60' : 'border-charcoal-600/60'}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded bg-charcoal-700 px-2 py-0.5 font-mono text-xs font-semibold text-slate-100">{r.code}</span>
        <span className="rounded border border-charcoal-600 px-1.5 py-0.5 text-xs text-slate-300">Priority {r.priority}</span>
        <span className={`rounded border px-1.5 py-0.5 text-xs font-medium ${STATUS_TONE[r.status]}`}>{requirementStatusLabel(r.status)}</span>
        {r.ltiov && <span className={`text-xs ${r.overdue ? 'font-semibold text-status-critical' : 'text-slate-400'}`}>{r.overdue ? 'Past its LTIOV ' : 'Of value until '}{r.ltiov}</span>}
        {r.owner_name && <span className="text-xs text-slate-400">Owner: {r.owner_name}</span>}
        {r.collection && (r.status === 'open' || r.status === 'partially_answered') && (
          <Link to="/collection" className={`text-xs hover:underline ${r.collection.active === 0 ? 'font-semibold text-status-critical' : 'text-accent-400'}`}>
            {r.collection.active === 0 ? 'Nothing being collected' : `${r.collection.active} collection task${r.collection.active === 1 ? '' : 's'} active`}
            {r.collection.reported > 0 ? `, ${r.collection.reported} reported` : ''}
          </Link>
        )}
      </div>
      <p className="mt-2 text-base text-slate-100">{r.question}</p>
      {r.answer && <p className="mt-1 border-l-2 border-status-good/60 pl-2 text-sm text-slate-300"><span className="sr-only">Answer: </span>{r.answer}</p>}
      <div className="mt-2 text-xs text-slate-400">
        {r.cases.length === 0 && r.hidden_cases === 0 ? 'No case is working on this yet.' : (
          <ul aria-label={`Cases for ${r.code}`} className="flex flex-wrap items-center gap-2">
            <li>Cases:</li>
            {r.cases.map((c) => (
              <li key={c.id} className="flex items-center gap-1">
                <Link to={`/investigations/${c.id}`} className="text-accent-400 hover:underline">{c.title}</Link><StatusPill status={c.status} />
                {editable && <button type="button" aria-label={`Unlink ${c.title} from ${r.code}`} className="min-h-6 px-1 text-status-critical hover:underline"
                  onClick={() => act(() => api.intel.unlinkRequirement(r.id, c.id), `${c.title} unlinked.`)}>×</button>}
              </li>
            ))}
            {r.hidden_cases > 0 && <li>+{r.hidden_cases} restricted</li>}
          </ul>
        )}
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
      {editable && !editing && <button type="button" aria-label={`Edit, answer or link cases for ${r.code}`} className="mt-2 min-h-6 text-xs text-accent-400 hover:underline" onClick={() => setEditing(true)}>Edit, answer or link cases</button>}
      {editing && (
        <div className="mt-3 space-y-3 border-t border-charcoal-700 pt-3">
          <form onSubmit={save} aria-label={`Edit ${r.code}`} className="grid gap-2 sm:grid-cols-3">
            <Field label="Status"><select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value as RequirementStatus)}>{REQUIREMENT_STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></Field>
            <Field label="Priority"><select className={inputClass} value={priority} onChange={(e) => setPriority(Number(e.target.value) as 1 | 2 | 3)}>{[1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}</select></Field>
            <Field label="Of value until (LTIOV)"><input type="date" className={inputClass} value={ltiov} onChange={(e) => setLtiov(e.target.value)} /></Field>
            <div className="sm:col-span-3"><Field label="Answer"><textarea className={inputClass} rows={3} value={answer} onChange={(e) => setAnswer(e.target.value)} maxLength={4000} /></Field></div>
            <div className="flex gap-2 sm:col-span-3"><Button type="submit">Save</Button><Button variant="secondary" onClick={() => setEditing(false)}>Cancel</Button></div>
          </form>
          <form onSubmit={find} aria-label={`Find a case for ${r.code}`} className="flex flex-wrap items-end gap-2">
            <div className="min-w-[12rem] flex-1"><Field label="Link a case"><input className={inputClass} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Title or description" /></Field></div>
            <Button type="submit" variant="secondary">Find cases</Button>
          </form>
          {found && (found.length === 0 ? <p className="text-xs text-slate-400">No other cases match.</p> : (
            <ul aria-label="Cases found" className="flex flex-wrap gap-2">
              {found.map((c) => (
                <li key={c.id}><button type="button" className="rounded-full border border-charcoal-600 px-3 py-1 text-xs text-slate-200 hover:border-accent-500"
                  onClick={() => act(() => api.intel.linkRequirement(r.id, c.id), `${c.title} linked to ${r.code}.`).then(() => setFound(null))}>Link {c.title}</button></li>
              ))}
            </ul>
          ))}
        </div>
      )}
    </li>
  )
}

/** Intelligence requirements: the questions that matter, how urgent they are, and which cases answer them. */
export function RequirementsPage() {
  const { user } = useAuth()
  const editable = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const list = useLoad(() => api.intel.requirements(), [])
  const [question, setQuestion] = useState('')
  const [priority, setPriority] = useState(2)
  const [ltiov, setLtiov] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const items = list.data ?? []
  const open = items.filter((r) => r.status === 'open' || r.status === 'partially_answered')
  const overdue = items.filter((r) => r.overdue).length
  const uncovered = open.filter((r) => r.cases.length + r.hidden_cases === 0).length

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const r = await api.intel.createRequirement({ question: question.trim(), priority, ltiov: ltiov || null, owner_user_id: editable ? user?.id : null })
      setQuestion(''); setLtiov(''); setPriority(2)
      setStatus(`${r.code} created.`)
      list.reload()
    } catch (err) { setError(errorText(err, 'Could not create the requirement.')) }
  }

  return (
    <div>
      <PageHeader title="Intelligence requirements" description="The questions the organization needs answered, by priority and by the latest time an answer is still useful (LTIOV), with the cases working on each." />
      <p role="status" className="sr-only">{status}</p>
      <div className="mb-4 grid gap-3 sm:grid-cols-4" aria-label="Requirement summary">
        {[['Open', open.length], ['Past their LTIOV', overdue], ['Open with no case', uncovered], ['Answered', items.filter((r) => r.status === 'answered').length]].map(([label, n]) => (
          <div key={label} className="rounded-lg border border-charcoal-600/60 bg-charcoal-800/60 px-4 py-3">
            <div className="text-xs text-slate-400">{label}</div>
            <div className={`text-2xl font-semibold ${(label === 'Past their LTIOV' || label === 'Open with no case') && Number(n) > 0 ? 'text-status-critical' : 'text-slate-100'}`}>{n}</div>
          </div>
        ))}
      </div>
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {items.length === 0 ? <Card><p className="text-sm text-slate-300">No requirements yet. Write the questions decision-makers need answered.</p></Card> : (
          <ul aria-label="Requirements" className="space-y-3">
            {items.map((r) => <RequirementCard key={`${r.id}:${r.updated_at}:${r.cases.length}`} r={r} editable={editable} onSaved={(m) => { setStatus(m); list.reload() }} />)}
          </ul>
        )}
      </LoadState>
      {editable && (
        <Card className="mt-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-200">New requirement</h2>
          <form onSubmit={create} aria-label="New requirement" className="grid gap-2 sm:grid-cols-[3fr_1fr_1fr_auto] sm:items-end">
            <Field label="Question"><input className={inputClass} value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000} required placeholder="e.g. Who is testing the depot perimeter, and why?" /></Field>
            <Field label="Priority"><select className={inputClass} value={priority} onChange={(e) => setPriority(Number(e.target.value))}>{[1, 2, 3].map((n) => <option key={n} value={n}>{n}{n === 1 ? ' (highest)' : ''}</option>)}</select></Field>
            <Field label="Of value until"><input type="date" className={inputClass} value={ltiov} onChange={(e) => setLtiov(e.target.value)} /></Field>
            <Button type="submit" disabled={!question.trim()}>Add</Button>
          </form>
          {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
          <p className="mt-2 text-xs text-slate-400">Codes are given in order (PIR-1, PIR-2 …); you become the owner.</p>
        </Card>
      )}
    </div>
  )
}
