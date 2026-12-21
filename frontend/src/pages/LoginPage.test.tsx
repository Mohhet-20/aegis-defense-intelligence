import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

const login = vi.hoisted(() => vi.fn((): Promise<unknown> => Promise.resolve({ status: 'signed_in' })))
const completeMfa = vi.hoisted(() => vi.fn((): Promise<unknown> => Promise.resolve()))
const exploreDemo = vi.hoisted(() => vi.fn(() => Promise.resolve()))
const completePasskey = vi.hoisted(() => vi.fn((): Promise<unknown> => Promise.resolve()))
vi.mock('../context/auth', () => ({
  useAuth: () => ({ user: null, loading: false, login, completeMfa, completePasskey, exploreDemo, logout: () => undefined }),
}))
import { LoginPage } from './LoginPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  login.mockClear()
  completeMfa.mockClear()
  exploreDemo.mockClear()
})

function stubDemo(body: unknown) {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify(body), { status: 200 }))))
}

const renderPage = () => render(<MemoryRouter><LoginPage /></MemoryRouter>)

describe('LoginPage public demo', () => {
  it('offers a guest session without showing any account or password', async () => {
    stubDemo({ enabled: true, reset_hours: 6 })
    const { container } = renderPage()
    const explore = await screen.findByRole('button', { name: 'Explore the live demo' })
    expect(screen.getByText(/resets every 6 h/)).toBeTruthy()
    expect(container.textContent).not.toMatch(/passwords*[:=]|DevPassword/i)
    expect(screen.queryByRole('button', { name: /administrator/i })).toBeNull()
    fireEvent.click(explore)
    await waitFor(() => expect(exploreDemo).toHaveBeenCalledTimes(1))
    expect(login).not.toHaveBeenCalled()
  })

  it('shows no demo panel and no password when the deployment is not a demo', async () => {
    stubDemo({ enabled: false })
    const { container } = renderPage()
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    expect(screen.queryByRole('button', { name: 'Explore the live demo' })).toBeNull()
    expect(container.textContent).not.toContain('DevPassword')
  })
})

describe('LoginPage two-factor step', () => {
  it('asks for a code after the password and sends it with the challenge token', async () => {
    stubDemo({ enabled: false })
    login.mockImplementationOnce(() => Promise.resolve({ status: 'mfa_required', mfaToken: 'challenge-1' }))
    renderPage()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'analyst' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'my-Passw0rd!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    const code = await screen.findByLabelText('Code')
    expect(screen.getByRole('heading', { name: 'Two-factor check' })).toBeTruthy()
    expect(code.getAttribute('autocomplete')).toBe('one-time-code')
    expect(document.activeElement).toBe(code)
    fireEvent.change(code, { target: { value: '123456' } })
    fireEvent.click(screen.getByRole('button', { name: 'Verify and sign in' }))
    await waitFor(() => expect(completeMfa).toHaveBeenCalledWith('challenge-1', '123456'))
  })

  it('shows a wrong code and lets the person go back to the password step', async () => {
    stubDemo({ enabled: false })
    login.mockImplementationOnce(() => Promise.resolve({ status: 'mfa_required', mfaToken: 'challenge-2' }))
    const { ApiError } = await import('../api/client')
    completeMfa.mockImplementationOnce(() => Promise.reject(new ApiError(401, 'Invalid or expired two-factor code', null)))
    renderPage()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'analyst' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'my-Passw0rd!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    fireEvent.change(await screen.findByLabelText('Code'), { target: { value: '000000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Verify and sign in' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/two-factor code/)
    expect(screen.getByLabelText('Code')).toBeTruthy()  // still on the code step
    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeTruthy()
  })
})

describe('LoginPage after an idle sign-out', () => {
  it('says why even when the redirect dropped the ?reason parameter, and only once', async () => {
    stubDemo({ enabled: false })
    sessionStorage.setItem('aegis-signed-out-reason', 'idle')
    renderPage()
    expect(screen.getByRole('status').textContent).toMatch(/signed out after a period of inactivity/)
    await waitFor(() => expect(sessionStorage.getItem('aegis-signed-out-reason')).toBeNull())
    cleanup()
    renderPage()
    expect(screen.queryByText(/period of inactivity/)).toBeNull()
  })
})

describe('LoginPage passkey step', () => {
  const stubPasskeys = () => {
    vi.stubGlobal('PublicKeyCredential', function PublicKeyCredential() {})
    Object.defineProperty(navigator, 'credentials', { value: {}, configurable: true })
  }
  afterEach(() => {
    vi.unstubAllGlobals()
    Reflect.deleteProperty(navigator, 'credentials')
  })

  const toCodeStep = async (passkey: boolean) => {
    stubDemo({ enabled: false })
    login.mockImplementationOnce(() => Promise.resolve({ status: 'mfa_required', mfaToken: 'challenge-p', passkey }))
    renderPage()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'analyst' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'my-Passw0rd!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await screen.findByLabelText('Code')
  }

  it('offers the passkey first when the account has one, with the code as the fallback', async () => {
    stubPasskeys()
    await toCodeStep(true)
    fireEvent.click(screen.getByRole('button', { name: 'Use a passkey' }))
    await waitFor(() => expect(completePasskey).toHaveBeenCalledWith('challenge-p'))
    expect(screen.getByRole('button', { name: 'Verify and sign in' })).toBeTruthy()
  })

  it('explains a cancelled prompt and keeps the code field', async () => {
    stubPasskeys()
    completePasskey.mockImplementationOnce(() => Promise.reject(new DOMException('cancelled', 'NotAllowedError')))
    await toCodeStep(true)
    fireEvent.click(screen.getByRole('button', { name: 'Use a passkey' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/cancelled\. Try again, or enter a code/)
    expect(screen.getByLabelText('Code')).toBeTruthy()
  })

  it('does not offer a passkey the account does not have', async () => {
    stubPasskeys()
    await toCodeStep(false)
    expect(screen.queryByRole('button', { name: 'Use a passkey' })).toBeNull()
  })
})
