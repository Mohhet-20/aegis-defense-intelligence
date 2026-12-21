import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describeUserAgent } from '../components/account/userAgent'

const logout = vi.hoisted(() => vi.fn())
vi.mock('../context/auth', () => ({
  useAuth: () => ({
    user: { id: 'u1', username: 'analyst', email: 'a@example.org', display_name: 'Ana Lyst', role: 'analyst',
            organization_id: 'o1', is_active: true, last_login_at: null },
    loading: false, login: vi.fn(), exploreDemo: vi.fn(), logout,
  }),
}))
import { AccountPage } from './AccountPage'

const SESSIONS = [
  { id: 's-this', created_at: '2026-12-13T08:00:00Z', last_used_at: '2026-12-13T09:00:00Z', expires_at: '2026-12-20T09:00:00Z',
    user_agent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36', current: true },
  { id: 's-phone', created_at: '2026-12-12T08:00:00Z', last_used_at: '2026-12-12T09:00:00Z', expires_at: '2026-12-19T09:00:00Z',
    user_agent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1', current: false },
]

type Call = { url: string; method: string }

function stubApi(routes: Record<string, (call: Call) => Response>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const call = { url: String(input), method: init?.method ?? 'GET' }
    calls.push(call)
    const key = Object.keys(routes).find((k) => `${call.method} ${call.url}`.endsWith(k))
    return Promise.resolve(key ? routes[key](call) : new Response('{}', { status: 404 }))
  }))
  return calls
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  logout.mockClear()
})

describe('describeUserAgent', () => {
  it('names common browsers and systems', () => {
    expect(describeUserAgent(SESSIONS[0].user_agent)).toBe('Chrome on Windows')
    expect(describeUserAgent(SESSIONS[1].user_agent)).toBe('Safari on iOS')
    expect(describeUserAgent('Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0')).toBe('Firefox on Linux')
    expect(describeUserAgent('python-httpx/0.29.0')).toBe('API client')
    expect(describeUserAgent(null)).toBe('Unknown client')
  })
})

describe('AccountPage sessions', () => {
  it('lists sessions, marks this one, and signs out another', async () => {
    let sessions = SESSIONS
    const calls = stubApi({
      'GET /api/v1/auth/sessions': () => json(sessions),
      'DELETE /api/v1/auth/sessions/s-phone': () => {
        sessions = SESSIONS.slice(0, 1)
        return new Response(null, { status: 204 })
      },
    })
    render(<MemoryRouter><AccountPage /></MemoryRouter>)
    expect(await screen.findByText('Safari on iOS')).toBeTruthy()
    expect(screen.getByText('This session')).toBeTruthy()
    // only the other session can be signed out individually
    const buttons = screen.getAllByRole('button', { name: 'Sign out' })
    expect(buttons).toHaveLength(1)
    fireEvent.click(buttons[0])
    await waitFor(() => expect(screen.queryByText('Safari on iOS')).toBeNull())
    expect(calls.some((c) => c.method === 'DELETE' && c.url.endsWith('/auth/sessions/s-phone'))).toBe(true)
  })

  it('explains a refusal from the server (for example shared demo accounts)', async () => {
    stubApi({
      'GET /api/v1/auth/sessions': () => json({ detail: 'Shared demo accounts cannot be changed in the public demo.' }, 403),
    })
    render(<MemoryRouter><AccountPage /></MemoryRouter>)
    expect(await screen.findByText(/Shared demo accounts cannot be changed/)).toBeTruthy()
  })
})

describe('AccountPage password change', () => {
  it('refuses mismatched passwords without calling the server', async () => {
    const calls = stubApi({ 'GET /api/v1/auth/sessions': () => json([]) })
    render(<MemoryRouter><AccountPage /></MemoryRouter>)
    fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'old-Passw0rd!' } })
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'New-Passw0rd-1' } })
    fireEvent.change(screen.getByLabelText('Repeat new password'), { target: { value: 'New-Passw0rd-2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText('The new passwords do not match.')).toBeTruthy()
    expect(calls.some((c) => c.url.endsWith('/auth/change-password'))).toBe(false)
  })

  it('changes the password and confirms that other sessions were signed out', async () => {
    const calls = stubApi({
      'GET /api/v1/auth/sessions': () => json([]),
      'POST /api/v1/auth/change-password': () => json({ access_token: 'new-access', refresh_token: null, token_type: 'bearer' }),
    })
    render(<MemoryRouter><AccountPage /></MemoryRouter>)
    fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'old-Passw0rd!' } })
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'New-Passw0rd-1' } })
    fireEvent.change(screen.getByLabelText('Repeat new password'), { target: { value: 'New-Passw0rd-1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText(/Every other session has been signed out/)).toBeTruthy()
    expect(calls.filter((c) => c.url.endsWith('/auth/change-password'))).toHaveLength(1)
  })
})
