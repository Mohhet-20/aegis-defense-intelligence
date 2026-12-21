import { PendingHandoversCard } from '../components/continuity/PendingHandoversCard'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { DueBadge } from '../components/investigations/DueBadge'
import { api } from '../api/client'
import { relativeTime } from '../components/notifications/relativeTime'
import { recentCases } from '../components/work/recentCases'
import { useAuth } from '../context/auth'
import type { MyWork, WorkInvestigation } from '../types/workspace'
import { Card, ErrorState, PageHeader, Spinner, StatusPill } from '../components/ui/Primitives'

function Section({ title, total, shown, empty, children }: { title: string; total: number; shown: number; empty: string; children: ReactNode }) {
  return (
    <Card>
      <h2 className="mb-3 flex items-baseline gap-2 text-sm font-semibold text-slate-200">
        {title}
        <span className="text-xs font-normal text-slate-400">{total}</span>
      </h2>
      {total === 0 ? <p className="text-sm text-slate-400">{empty}</p> : children}
      {total > shown && <p className="mt-2 text-xs text-slate-400">Showing the first {shown} of {total}.</p>}
    </Card>
  )
}

function CaseList({ items, label }: { items: WorkInvestigation[]; label: string }) {
  return (
    <ul aria-label={label} className="divide-y divide-charcoal-700">
      {items.map((i) => (
        <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
          <div className="min-w-0">
            <Link to={`/investigations/${i.id}`} className="text-sm font-medium text-accent-400 hover:underline">
              {i.title}
            </Link>
            {i.is_restricted && <span className="ml-2 text-xs text-slate-400">restricted</span>}
            <div className="text-xs text-slate-400">
              updated <time dateTime={i.updated_at}>{relativeTime(i.updated_at)}</time>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <DueBadge due={i.due_date} status={i.status} />
            <StatusPill status={i.priority} />
            <StatusPill status={i.status} />
          </div>
        </li>
      ))}
    </ul>
  )
}

/** What is waiting for me across investigations: assigned cases, cases to review, open questions. */
export function MyWorkPage() {
  const [work, setWork] = useState<MyWork | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [taskNote, setTaskNote] = useState<string | null>(null)
  const { user } = useAuth()
  const canTick = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const recent = recentCases(user?.id)

  async function markDone(t: NonNullable<MyWork['tasks']>[number]) {
    setTaskNote(null)
    try {
      await api.workspace.updateTask(t.investigation_id, t.task_id, { done: true })
      setWork((w) => (w ? { ...w, tasks: (w.tasks ?? []).filter((x) => x.task_id !== t.task_id), tasks_total: Math.max(0, (w.tasks_total ?? 1) - 1) } : w))
      setTaskNote(`Marked “${t.title}” done.`)
    } catch (e) {
      setTaskNote(`Could not mark “${t.title}” done: ${(e as Error).message}`)
    }
  }

  useEffect(() => {
    api.workspace.myWork().then(setWork, (e: Error) => setError(e.message))
  }, [])

  const waiting = work ? work.assigned_total + work.to_review_total + work.questions_total + (work.tasks_total ?? 0) : 0
  return (
    <div>
      <PageHeader
        title="My Work"
        description={
          work ? (
            waiting === 0 ? 'Nothing is waiting for you.' : (
              <>
                {`${waiting} ${waiting === 1 ? 'item is' : 'items are'} waiting for you across investigations.`}
                {(work.overdue_total ?? 0) > 0 && (
                  <>
                    {' '}
                    <Link to="/investigations?show=assigned&sort=due_date:asc" className="text-accent-400 underline underline-offset-2">
                      {`${work.overdue_total} assigned ${work.overdue_total === 1 ? 'case is' : 'cases are'} overdue.`}
                    </Link>
                  </>
                )}
              </>
            )
          ) : 'Investigations assigned to you, cases waiting for your review, questions put to you and your tasks.'
        }
      />
      {error && <ErrorState message={error} />}
      <PendingHandoversCard />
      <p role="status" className="mb-3 text-sm text-slate-300 empty:mb-0">{taskNote ?? ''}</p>
      {!work && !error && <Spinner />}
      {work && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Section title="Questions for you" total={work.questions_total} shown={work.questions.length} empty="No open review questions are assigned to you.">
            <ul aria-label="Questions for you" className="divide-y divide-charcoal-700">
              {work.questions.map((q) => (
                <li key={q.note_id} className="py-2">
                  <p className="whitespace-pre-line text-sm text-slate-200">{q.body}</p>
                  <div className="mt-0.5 text-xs text-slate-400">
                    {q.author_name ?? 'Someone'} asked{' '}
                    <time dateTime={q.created_at}>{relativeTime(q.created_at)}</time> in{' '}
                    <Link to={`/investigations/${q.investigation_id}?tab=notes`} className="text-accent-400 hover:underline">
                      {q.investigation_title}
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          </Section>
          <Section title="Tasks for you" total={work.tasks_total ?? 0} shown={work.tasks?.length ?? 0} empty="No open task is assigned to you.">
            <ul aria-label="Tasks for you" className="divide-y divide-charcoal-700">
              {(work.tasks ?? []).map((t) => (
                <li key={t.task_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="text-sm text-slate-200">{t.title}</p>
                    <div className="text-xs text-slate-400">
                      in{' '}
                      <Link to={`/investigations/${t.investigation_id}`} className="text-accent-400 hover:underline">
                        {t.investigation_title}
                      </Link>
                    </div>
                  </div>
                  <span className="flex items-center gap-3">
                    <DueBadge due={t.due_date} status="open" />
                    {canTick && (
                      <button type="button" onClick={() => markDone(t)} aria-label={`Mark done: ${t.title}`}
                        className="rounded-md border border-charcoal-600 px-2 py-0.5 text-xs text-slate-200 hover:border-status-good hover:text-status-good">
                        Mark done
                      </button>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </Section>
          <Section title="Waiting for your review" total={work.to_review_total} shown={work.to_review.length} empty="No investigation is waiting for your review.">
            <CaseList items={work.to_review} label="Waiting for your review" />
          </Section>
          <div className="lg:col-span-2">
            <Section title="Assigned to you" total={work.assigned_total} shown={work.assigned.length} empty="No investigation in progress is assigned to you.">
              <CaseList items={work.assigned} label="Assigned to you" />
            </Section>
          </div>
          {recent.length > 0 && (
            <div className="lg:col-span-2">
              <Card>
                <h2 className="mb-3 text-sm font-semibold text-slate-200">Recently viewed</h2>
                <ul aria-label="Recently viewed" className="flex flex-wrap gap-2">
                  {recent.map((c) => (
                    <li key={c.id}>
                      <Link to={`/investigations/${c.id}`} className="inline-block rounded-full border border-charcoal-600 bg-charcoal-800 px-3 py-1 text-xs text-slate-200 hover:border-accent-500 hover:underline">
                        {c.title}
                      </Link>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-xs text-slate-400">Kept in this browser only and cleared when you sign out.</p>
              </Card>
            </div>
          )}
          <div className="lg:col-span-2">
            <Section title="Following" total={work.following_total} shown={work.following.length} empty="You follow no open investigation. Use Follow on an investigation to hear about its notes and status changes.">
              <CaseList items={work.following} label="Following" />
            </Section>
          </div>
        </div>
      )}
    </div>
  )
}
