import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/auth'
import { Button, Modal } from '../ui/Primitives'
import { idlePhase, markIdleSignOut, readLastActivity, writeLastActivity, type IdlePhase } from './idle'

const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const
const TICK_MS = 1000
const WRITE_EVERY_MS = 5000

const samePhase = (a: IdlePhase, b: IdlePhase) =>
  a.phase === b.phase && (a.phase !== 'warning' || (b.phase === 'warning' && a.secondsLeft === b.secondsLeft))

/** Signs the user out after SESSION_IDLE_TIMEOUT_MINUTES without input in any tab, with a
 *  one-minute warning that a single action dismisses (WCAG 2.2.1, Timing Adjustable). */
export function IdleSessionGuard() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const minutes = user?.idle_timeout_minutes ?? 0
  const [phase, setPhase] = useState<IdlePhase>({ phase: 'active' })
  const local = useRef(0) // set when the effect starts
  const lastWrite = useRef(0)

  useEffect(() => {
    if (minutes <= 0) return
    local.current = Date.now()
    writeLastActivity(local.current)
    const onActivity = () => {
      local.current = Date.now()
      if (local.current - lastWrite.current > WRITE_EVERY_MS) {
        lastWrite.current = local.current
        writeLastActivity(local.current)
      }
    }
    // While the warning is showing, only the dialog's buttons (or Escape, via the Modal) extend the session.
    const listen = () => {
      if (!document.querySelector('[data-idle-warning]')) onActivity()
    }
    ACTIVITY_EVENTS.forEach((t) => window.addEventListener(t, listen, { passive: true }))
    const tick = window.setInterval(() => {
      const now = Date.now()
      const last = Math.max(local.current, readLastActivity(local.current))
      const next = idlePhase(last, now, minutes)
      if (next.phase === 'expired') {
        window.clearInterval(tick)
        markIdleSignOut()
        logout()
        navigate('/login?reason=idle', { replace: true })
        return
      }
      setPhase((p) => (samePhase(p, next) ? p : next))
    }, TICK_MS)
    return () => {
      ACTIVITY_EVENTS.forEach((t) => window.removeEventListener(t, listen))
      window.clearInterval(tick)
    }
  }, [minutes, logout, navigate])

  if (phase.phase !== 'warning') return null

  const stay = () => {
    local.current = Date.now()
    lastWrite.current = local.current
    writeLastActivity(local.current)
    setPhase({ phase: 'active' })
  }

  return (
    <Modal title="Still there?" onClose={stay}>
      <div data-idle-warning className="space-y-4">
        <p className="text-sm text-slate-300">
          You have been inactive for a while. For security you will be signed out in{' '}
          <strong className="text-slate-100" aria-live="off">{phase.secondsLeft} seconds</strong>.
        </p>
        <p className="sr-only" aria-live="assertive">
          {phase.secondsLeft === 60 || phase.secondsLeft === 30 || phase.secondsLeft === 10 ? `Signing out in ${phase.secondsLeft} seconds.` : ''}
        </p>
        <div className="flex gap-2">
          <Button onClick={stay}>Stay signed in</Button>
          <Button
            variant="secondary"
            onClick={() => {
              logout()
              navigate('/login', { replace: true })
            }}
          >
            Sign out now
          </Button>
        </div>
      </div>
    </Modal>
  )
}
