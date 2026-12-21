/** "just now", "5 min ago", "3 h ago", "2 d ago", then a date. `now` is injectable for tests. */
export function relativeTime(iso: string, now: number = Date.now()): string {
  const diff = Math.max(0, now - new Date(iso).getTime())
  const min = Math.floor(diff / 60000)
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min ago`
  const h = Math.floor(min / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.floor(h / 24)
  if (d < 7) return `${d} d ago`
  return new Date(iso).toLocaleDateString()
}

/** Fired after notifications change here (read, read-all) so the header count refreshes at once. */
export const NOTIFICATIONS_CHANGED = 'aegis:notifications-changed'

/** Notices about the reader's own account (new sign-in, password, two-factor), as opposed to watchlist matches. */
export const isSecurityNotice = (kind: string) => kind.startsWith('security_')

/** Investigation work aimed at the reader: a mention, a review question, an assignment, a membership. */
export const isCollaborationNotice = (kind: string) => kind.startsWith('investigation_')
