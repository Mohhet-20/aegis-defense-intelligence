import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { IdleSessionGuard } from './IdleSessionGuard'
import { idlePhase, LAST_ACTIVITY_KEY } from './idle'

const logout = vi.fn()
let minutes = 2
vi.mock('../../context/auth', () => ({ useAuth: () => ({ user: { idle_timeout_minutes: minutes }, logout }) }))

function Where() {
  const l = useLocation()
  return <div data-testid="where">{l.pathname + l.search}</div>
}

const renderGuard = () =>
  render(
    <MemoryRouter initialEntries={['/events']}>
      <IdleSessionGuard />
      <Routes>
        <Route path="*" element={<Where />} />
      </Routes>
    </MemoryRouter>,
  )

const advance = (ms: number) => act(() => vi.advanceTimersByTime(ms))

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-12-14T10:00:00Z'))
  localStorage.clear()
  sessionStorage.clear()
  logout.mockReset()
  minutes = 2
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('idlePhase', () => {
  const t0 = Date.parse('2026-12-14T10:00:00Z')
  it('is active, then warns in the last minute, then expires; 0 means never', () => {
    expect(idlePhase(t0, t0 + 59_000, 2)).toEqual({ phase: 'active' })
    expect(idlePhase(t0, t0 + 61_000, 2)).toEqual({ phase: 'warning', secondsLeft: 59 })
    expect(idlePhase(t0, t0 + 120_000, 2)).toEqual({ phase: 'expired' })
    expect(idlePhase(t0, t0 + 10 * 3_600_000, 0)).toEqual({ phase: 'active' })
  })
})

describe('IdleSessionGuard', () => {
  it('warns a minute before, and one click keeps the session', () => {
    renderGuard()
    advance(59_000)
    expect(screen.queryByRole('dialog')).toBeNull()
    advance(2_000)
    const dialog = screen.getByRole('dialog', { name: 'Still there?' })
    expect(dialog.textContent).toContain('59 seconds')
    // Ordinary activity behind the dialog does not silently dismiss it...
    fireEvent.keyDown(window, { key: 'a' })
    advance(1_000)
    expect(screen.getByRole('dialog')).toBeTruthy()
    // ...the explicit choice does.
    fireEvent.click(screen.getByRole('button', { name: 'Stay signed in' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    advance(100_000)
    expect(logout).not.toHaveBeenCalled()
  })

  it('signs out at the limit and says why on the sign-in page', () => {
    renderGuard()
    advance(121_000)
    expect(logout).toHaveBeenCalledTimes(1)
    expect(screen.getByTestId('where').textContent).toBe('/login?reason=idle')
    // Also kept where the redirect after clearing the user cannot overwrite it.
    expect(sessionStorage.getItem('aegis-signed-out-reason')).toBe('idle')
  })

  it('activity in another tab keeps this one signed in', () => {
    renderGuard()
    advance(90_000)
    act(() => localStorage.setItem(LAST_ACTIVITY_KEY, String(Date.now())))
    advance(50_000) // 50 s after the other tab's activity: well inside the limit
    expect(logout).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('does nothing when the timeout is off', () => {
    minutes = 0
    renderGuard()
    advance(24 * 3_600_000)
    expect(logout).not.toHaveBeenCalled()
  })
})
