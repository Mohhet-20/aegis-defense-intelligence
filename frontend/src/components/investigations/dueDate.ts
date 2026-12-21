/** How a due date reads for a case: overdue, due today, due soon, or just the date. */
export type DueTone = 'overdue' | 'soon' | 'later' | 'done'
export interface DueInfo { tone: DueTone; text: string }

const FINISHED = new Set(['closed', 'archived'])
const DAY = 86_400_000

/** `due` is a calendar date (YYYY-MM-DD); `today` defaults to the viewer's local date. */
export function dueInfo(due: string | null | undefined, status: string, today: Date = new Date()): DueInfo | null {
  if (!due) return null
  const [y, m, d] = due.split('-').map(Number)
  if (!y || !m || !d) return null
  const dueDay = Date.UTC(y, m - 1, d)
  const todayDay = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  const days = Math.round((dueDay - todayDay) / DAY)
  const date = new Date(dueDay).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
  if (FINISHED.has(status)) return { tone: 'done', text: `Due ${date}` }
  if (days < 0) return { tone: 'overdue', text: `Overdue by ${-days} day${days === -1 ? '' : 's'}` }
  if (days === 0) return { tone: 'soon', text: 'Due today' }
  if (days <= 3) return { tone: 'soon', text: `Due in ${days} day${days === 1 ? '' : 's'}` }
  return { tone: 'later', text: `Due ${date}` }
}
