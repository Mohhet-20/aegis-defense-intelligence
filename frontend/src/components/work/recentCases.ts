/** Investigations this person opened recently, kept in this browser only (per user, at most 8).
 *  Cleared on sign-out, so a shared machine does not show the next person someone else's case titles. */
export interface RecentCase { id: string; title: string; at: string }

const PREFIX = 'aegis.recent-cases.'
const MAX = 8

function read(userId: string): RecentCase[] {
  try {
    const raw = JSON.parse(localStorage.getItem(PREFIX + userId) ?? '[]') as unknown
    return Array.isArray(raw) ? raw.filter((r): r is RecentCase => typeof r?.id === 'string' && typeof r?.title === 'string').slice(0, MAX) : []
  } catch {
    return []
  }
}

export function recentCases(userId: string | undefined): RecentCase[] {
  return userId ? read(userId) : []
}

export function rememberCase(userId: string | undefined, c: { id: string; title: string }, now = new Date()): void {
  if (!userId) return
  const next = [{ id: c.id, title: c.title, at: now.toISOString() }, ...read(userId).filter((r) => r.id !== c.id)].slice(0, MAX)
  try {
    localStorage.setItem(PREFIX + userId, JSON.stringify(next))
  } catch {
    // storage full or disabled: the list is a convenience only
  }
}

/** A case that no longer opens (deleted, or access removed) drops out of the list. */
export function forgetCase(userId: string | undefined, id: string): void {
  if (!userId) return
  try {
    localStorage.setItem(PREFIX + userId, JSON.stringify(read(userId).filter((r) => r.id !== id)))
  } catch {
    // ignore
  }
}

export function clearRecentCases(): void {
  try {
    Object.keys(localStorage).filter((k) => k.startsWith(PREFIX)).forEach((k) => localStorage.removeItem(k))
  } catch {
    // ignore
  }
}
