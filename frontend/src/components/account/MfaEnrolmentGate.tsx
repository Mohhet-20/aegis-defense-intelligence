import { useState } from 'react'
import { useAuth } from '../../context/auth'
import { Button } from '../ui/Primitives'
import { TwoFactorCard } from './TwoFactorCard'

/** Shown instead of the app when the organization requires two-factor sign-in for the
 *  user's role and they have not set it up. The server enforces the same rule (the
 *  session's access token only reaches the enrolment endpoints), so this screen is the
 *  way forward, not the barrier. */
export function MfaEnrolmentGate() {
  const { user, logout, refreshSession } = useAuth()
  const [problem, setProblem] = useState<string | null>(null)

  const continueToApp = async () => {
    setProblem(null)
    try {
      await refreshSession()
    } catch {
      setProblem('Two-factor sign-in is on, but the session could not be refreshed. Sign out and sign in again with a code.')
    }
  }

  return (
    <div className="min-h-screen bg-navy-950 text-slate-200">
      <header className="flex items-center justify-between border-b border-charcoal-700/60 px-5 py-4">
        <div className="flex items-center gap-2">
          <div aria-hidden="true" className="flex h-7 w-7 items-center justify-center rounded-sm bg-accent-600 text-xs font-bold text-white">AE</div>
          <div className="text-sm font-semibold text-slate-100">AEGIS</div>
        </div>
        <Button variant="secondary" onClick={logout}>Sign out</Button>
      </header>
      <main id="main-content" tabIndex={-1} className="mx-auto max-w-2xl space-y-5 px-5 py-10 focus:outline-hidden">
        <div className="space-y-2">
          <h1 className="text-2xl font-semibold text-slate-100">Set up two-factor sign-in to continue</h1>
          <p className="text-sm leading-relaxed text-slate-300">
            Your organization requires two-factor sign-in for the <span className="font-medium capitalize text-slate-100">{user?.role}</span> role.
            It takes about a minute: you will need your password and an authenticator app on your phone. Until it is on, this
            account can only reach this page.
          </p>
        </div>
        <TwoFactorCard onEnabled={() => void continueToApp()} />
        {problem && (
          <p role="alert" className="text-sm text-red-300">
            {problem}
          </p>
        )}
        <p className="text-xs text-slate-400">
          Lost access to your authenticator later? Use a recovery code, or ask an administrator to reset two-factor for your account.
        </p>
      </main>
    </div>
  )
}
