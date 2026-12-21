import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Button, Card, ErrorState, Field, inputClass } from '../ui/Primitives'
import { DueBadge } from './DueBadge'
import { LoadState } from './InvestigationBits'
import { errorText, useLoad } from './useLoad'

/** The case checklist: open tasks first (earliest due first), done ones after. */
export function TasksCard({ investigationId, editable }: { investigationId: string; editable: boolean }) {
  const tasks = useLoad(() => api.workspace.tasks(investigationId), [investigationId])
  const people = useLoad(() => api.workspace.mentionable(investigationId), [investigationId])
  const [title, setTitle] = useState('')
  const [assignee, setAssignee] = useState('')
  const [due, setDue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const name = (id: string | null) => {
    if (!id) return null
    const p = people.data?.find((u) => u.id === id)
    return p ? p.display_name || p.username : 'someone'
  }

  async function run(fn: () => Promise<unknown>, after?: () => void) {
    setError(null)
    setBusy(true)
    try {
      await fn()
      after?.()
      tasks.reload()
    } catch (e) {
      setError(errorText(e, 'Could not change the task.'))
    } finally {
      setBusy(false)
    }
  }

  const add = (e: FormEvent) => {
    e.preventDefault()
    void run(
      () => api.workspace.createTask(investigationId, { title: title.trim(), assignee_user_id: assignee || undefined, due_date: due || undefined }),
      () => {
        setTitle('')
        setAssignee('')
        setDue('')
      },
    )
  }

  const open = tasks.data?.filter((t) => !t.done_at).length ?? 0
  const done = (tasks.data?.length ?? 0) - open
  return (
    <Card>
      <h2 className="mb-1 text-sm font-semibold text-slate-200">Tasks</h2>
      {tasks.data && tasks.data.length > 0 && (
        <p className="mb-2 text-xs text-slate-400">
          {open} open, {done} done
        </p>
      )}
      {error && <ErrorState message={error} />}
      <LoadState loading={tasks.loading && !tasks.data} error={tasks.error}>
        {tasks.data && tasks.data.length === 0 && <p className="text-sm text-slate-400">No tasks yet.</p>}
        <ul aria-label="Tasks" className="divide-y divide-charcoal-700">
          {(tasks.data ?? []).map((t) => (
            <li key={t.id} className="flex items-start gap-2 py-1.5">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 accent-accent-500"
                checked={!!t.done_at}
                disabled={!editable || busy}
                aria-label={`${t.done_at ? 'Reopen' : 'Done:'} ${t.title}`}
                onChange={(e) => void run(() => api.workspace.updateTask(investigationId, t.id, { done: e.target.checked }))}
              />
              <div className="min-w-0 flex-1">
                <span className={`text-sm ${t.done_at ? 'text-slate-400 line-through' : 'text-slate-200'}`}>{t.title}</span>
                <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
                  {t.assignee_user_id && <span>for {name(t.assignee_user_id)}</span>}
                  {t.due_date && <DueBadge due={t.due_date} status={t.done_at ? 'closed' : 'open'} />}
                </div>
              </div>
              {editable && (
                <button
                  type="button"
                  disabled={busy}
                  className="min-h-6 text-xs text-status-critical hover:underline disabled:opacity-50"
                  aria-label={`Delete task: ${t.title}`}
                  onClick={() => void run(() => api.workspace.deleteTask(investigationId, t.id))}
                >
                  Delete
                </button>
              )}
            </li>
          ))}
        </ul>
      </LoadState>
      {editable && (
        <form onSubmit={add} className="mt-3 space-y-2">
          <Field label="New task">
            <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} required placeholder="What needs doing?" />
          </Field>
          <div className="flex flex-wrap items-end gap-2">
            <Field label="For">
              <select className={inputClass} value={assignee} onChange={(e) => setAssignee(e.target.value)}>
                <option value="">Nobody yet</option>
                {(people.data ?? []).map((u) => (
                  <option key={u.id} value={u.id}>{u.display_name || u.username}</option>
                ))}
              </select>
            </Field>
            <Field label="Due">
              <input type="date" className={inputClass} value={due} onChange={(e) => setDue(e.target.value)} min="2000-01-01" max="2100-12-31" />
            </Field>
            <Button type="submit" disabled={busy || !title.trim()}>Add task</Button>
          </div>
        </form>
      )}
    </Card>
  )
}
