// Idle sign-out timing, shared by every open tab through localStorage.

export const LAST_ACTIVITY_KEY = 'aegis-last-activity'
export const WARNING_SECONDS = 60

export type IdlePhase = { phase: 'active' } | { phase: 'warning'; secondsLeft: number } | { phase: 'expired' }

/** Where an idle timer stands, given the last activity and the limit. */
export function idlePhase(lastActivity: number, now: number, timeoutMinutes: number): IdlePhase {
  if (timeoutMinutes <= 0) return { phase: 'active' }
  const left = Math.ceil((lastActivity + timeoutMinutes * 60_000 - now) / 1000)
  if (left <= 0) return { phase: 'expired' }
  if (left <= WARNING_SECONDS) return { phase: 'warning', secondsLeft: left }
  return { phase: 'active' }
}

export function readLastActivity(fallback: number): number {
  try {
    const v = Number(localStorage.getItem(LAST_ACTIVITY_KEY))
    return Number.isFinite(v) && v > 0 ? Math.max(v, 0) : fallback
  } catch {
    return fallback
  }
}

export function writeLastActivity(at: number): void {
  try {
    localStorage.setItem(LAST_ACTIVITY_KEY, String(at))
  } catch {
    // storage blocked: this tab still tracks its own activity
  }
}

// Why the last sign-out happened, for the sign-in page. A query parameter alone is not enough: the
// redirect that follows clearing the user can replace the URL before the sign-in page reads it.
const SIGNED_OUT_REASON_KEY = 'aegis-signed-out-reason'

export function markIdleSignOut(): void {
  try {
    sessionStorage.setItem(SIGNED_OUT_REASON_KEY, 'idle')
  } catch {
    // storage blocked: the ?reason=idle parameter still carries it in most cases
  }
}

export function wasIdleSignOut(): boolean {
  try {
    return sessionStorage.getItem(SIGNED_OUT_REASON_KEY) === 'idle'
  } catch {
    return false
  }
}

export function clearIdleSignOut(): void {
  try {
    sessionStorage.removeItem(SIGNED_OUT_REASON_KEY)
  } catch {
    // nothing to clear
  }
}
