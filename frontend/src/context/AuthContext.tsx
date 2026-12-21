import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { clearRecentCases } from '../components/work/recentCases'
import { api, clearTokens, getAccessToken, MFA_ENROLMENT_EVENT, setAccessToken, SESSION_EXPIRED_EVENT, tryRefresh } from '../api/client'
import { signWithPasskey } from '../auth/webauthn'
import type { CurrentUser } from '../types/api'
import { AuthContext, type LoginResult } from './auth'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null)
  const [loading, setLoading] = useState(true)

  const loadCurrentUser = useCallback(async () => {
    // No token in memory after a reload: try to restore the session from the HttpOnly cookie.
    if (!getAccessToken() && !(await tryRefresh())) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const me = await api.auth.me()
      setUser(me)
    } catch {
      clearTokens()
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadCurrentUser()
  }, [loadCurrentUser])

  useEffect(() => {
    const onExpired = () => setUser(null)
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired)
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired)
  }, [])

  useEffect(() => {
    const onEnrolmentRequired = () => {
      api.auth.me().then(setUser, () => undefined)
    }
    window.addEventListener(MFA_ENROLMENT_EVENT, onEnrolmentRequired)
    return () => window.removeEventListener(MFA_ENROLMENT_EVENT, onEnrolmentRequired)
  }, [])

  const refreshSession = useCallback(async () => {
    if (await tryRefresh()) setUser(await api.auth.me())
  }, [])

  const finishSignIn = useCallback(async (accessToken: string) => {
    setAccessToken(accessToken)
    setUser(await api.auth.me())
  }, [])

  const login = useCallback(
    async (usernameOrEmail: string, password: string): Promise<LoginResult> => {
      const result = await api.auth.login(usernameOrEmail, password)
      if ('mfa_required' in result) return { status: 'mfa_required', mfaToken: result.mfa_token, passkey: !!result.passkey }
      await finishSignIn(result.access_token)
      return { status: 'signed_in' }
    },
    [finishSignIn],
  )

  const completeMfa = useCallback(
    async (mfaToken: string, code: string) => finishSignIn((await api.auth.loginMfa(mfaToken, code)).access_token),
    [finishSignIn],
  )

  const completePasskey = useCallback(
    async (mfaToken: string) => {
      const { challenge_id, options } = await api.auth.loginPasskeyOptions(mfaToken)
      const credential = await signWithPasskey(options)
      await finishSignIn((await api.auth.loginPasskey(mfaToken, challenge_id, credential)).access_token)
    },
    [finishSignIn],
  )

  const exploreDemo = useCallback(async () => {
    const tokens = await api.auth.demoSession()
    setAccessToken(tokens.access_token)
    const me = await api.auth.me()
    setUser(me)
  }, [])

  const logout = useCallback(() => {
    clearTokens()
    clearRecentCases()
    setUser(null)
    api.auth.logout().catch(() => undefined) // best effort: clear the refresh cookie on the server
  }, [])

  return <AuthContext.Provider value={{ user, loading, login, completeMfa, completePasskey, exploreDemo, logout, refreshSession }}>{children}</AuthContext.Provider>
}
