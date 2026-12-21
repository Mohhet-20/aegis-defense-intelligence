import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { MyWork } from '../../types/workspace'

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** One line on the Overview: what is waiting for the signed-in person, linking to My Work.
 *  Renders nothing when nothing is waiting (or the queue cannot be read). */
export function WaitingForYou() {
  const [work, setWork] = useState<MyWork | null>(null)

  useEffect(() => {
    api.workspace.myWork().then(setWork, () => setWork(null))
  }, [])

  if (!work) return null
  const parts = [
    work.questions_total && plural(work.questions_total, 'question for you', 'questions for you'),
    work.tasks_total && plural(work.tasks_total, 'task', 'tasks'),
    work.to_review_total && plural(work.to_review_total, 'investigation to review', 'investigations to review'),
    work.assigned_total && plural(work.assigned_total, 'investigation assigned to you', 'investigations assigned to you'),
    work.overdue_total && plural(work.overdue_total, 'overdue', 'overdue'),
  ].filter(Boolean) as string[]
  if (parts.length === 0) return null

  return (
    <section aria-label="Waiting for you" className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border border-accent-500/30 bg-accent-500/10 px-4 py-2.5 text-sm">
      <span className="text-slate-200">
        <strong className="font-semibold">Waiting for you:</strong> {parts.join(', ')}.
      </span>
      <Link to="/my-work" className="font-medium text-accent-400 underline-offset-4 hover:underline">
        Open My Work
      </Link>
    </section>
  )
}
