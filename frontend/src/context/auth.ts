import { createContext, useContext } from 'react'
import type { CurrentUser } from '../types/api'

// The auth context object and its hook live here (not in AuthContext.tsx) so that
// file exports only a component, which keeps React Fast Refresh working.

export type LoginResult = { status: 'signed_in' } | { status: 'mfa_required'; mfaToken: string; passkey: boolean }

export interface AuthState {
  user: CurrentUser | null
  loading: boolean
  /** Resolves to "signed_in", or to a challenge token when a two-factor code is needed. */
  login: (usernameOrEmail: string, password: string) => Promise<LoginResult>
  /** Second step after a challenge: an authenticator code or a recovery code. */
  completeMfa: (mfaToken: string, code: string) => Promise<void>
  /** The same step with a passkey (the browser asks the person to confirm with their device). */
  completePasskey: (mfaToken: string) => Promise<void>
  /** Public demo only: a guest session as the analyst account, no password involved. */
  exploreDemo: () => Promise<void>
  logout: () => void
  /** Exchange the refresh cookie for a new access token and reload the user: after finishing
   *  two-factor enrolment this lifts an enrolment-only session. */
  refreshSession: () => Promise<void>
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
