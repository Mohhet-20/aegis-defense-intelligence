import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MfaEnrolmentGate } from './MfaEnrolmentGate'

const logout = vi.fn()
vi.mock('../../context/auth', () => ({
  useAuth: () => ({ user: { role: 'analyst', mfa_enrolment_required: true }, logout, refreshSession: vi.fn() }),
}))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('MfaEnrolmentGate', () => {
  it('explains the requirement, offers setup and a way out', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({ enabled: false, pending: false, enabled_at: null, recovery_codes_remaining: 0 })))))
    render(<MfaEnrolmentGate />)
    expect(screen.getByRole('heading', { level: 1, name: 'Set up two-factor sign-in to continue' })).toBeTruthy()
    expect(screen.getByText('analyst')).toBeTruthy()
    expect(await screen.findByRole('button', { name: 'Set up two-factor authentication' })).toBeTruthy()
    screen.getByRole('button', { name: 'Sign out' }).click()
    expect(logout).toHaveBeenCalled()
  })
})
