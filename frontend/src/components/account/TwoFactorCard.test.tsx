import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { TwoFactorCard } from './TwoFactorCard'
import type { MfaStatus } from '../../types/api'

type Call = { url: string; method: string; body: unknown }
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

function stubApi(routes: Record<string, (call: Call) => Response>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const call = { url: String(input), method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : null }
    calls.push(call)
    const key = Object.keys(routes).find((k) => `${call.method} ${call.url}`.endsWith(k))
    return Promise.resolve(key ? routes[key](call) : json({ detail: 'not stubbed' }, 404))
  }))
  return calls
}

const OFF: MfaStatus = { enabled: false, pending: false, enabled_at: null, recovery_codes_remaining: 0, passkeys: 0 }
const ON: MfaStatus = { enabled: true, pending: false, enabled_at: '2026-12-13T10:00:00Z', recovery_codes_remaining: 10, passkeys: 0 }
const CODES = Array.from({ length: 10 }, (_, i) => `abcde-fgh${i}k`)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('TwoFactorCard', () => {
  it('walks through setup: password, QR and key, code, then recovery codes shown once', async () => {
    let status = OFF
    const calls = stubApi({
      'GET /api/v1/auth/mfa': () => json(status),
      'POST /api/v1/auth/mfa/setup': () => json({ secret: 'JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP', otpauth_uri: 'otpauth://totp/AEGIS:analyst?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP&issuer=AEGIS' }),
      'POST /api/v1/auth/mfa/enable': (c) => {
        if ((c.body as { code: string }).code !== '123456') return json({ detail: 'That code is not valid.' }, 400)
        status = ON
        return json({ recovery_codes: CODES })
      },
    })
    const onEnabled = vi.fn()
    render(<TwoFactorCard onEnabled={onEnabled} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up two-factor authentication' }))
    fireEvent.change(screen.getByLabelText('Confirm with your password'), { target: { value: 'my-Passw0rd!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    expect(await screen.findByRole('img', { name: 'QR code for your authenticator app' })).toBeTruthy()
    expect(screen.getByText('JBSW Y3DP EHPK 3PXP JBSW Y3DP EHPK 3PXP')).toBeTruthy()
    expect(calls.find((c) => c.url.endsWith('/mfa/setup'))?.body).toEqual({ current_password: 'my-Passw0rd!' })

    const code = screen.getByLabelText('Code from your authenticator app')
    fireEvent.change(code, { target: { value: '000000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Turn on' }))
    expect(await screen.findByText('That code is not valid.')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Code from your authenticator app'), { target: { value: '123456' } })
    fireEvent.click(screen.getByRole('button', { name: 'Turn on' }))

    const list = await screen.findByRole('list', { name: 'Recovery codes' })
    expect(list.querySelectorAll('li')).toHaveLength(10)
    expect(onEnabled).not.toHaveBeenCalled() // not before the codes are acknowledged
    fireEvent.click(screen.getByRole('button', { name: 'I have saved them' }))
    await waitFor(() => expect(screen.queryByRole('list', { name: 'Recovery codes' })).toBeNull())
    expect(onEnabled).toHaveBeenCalledTimes(1)
    expect(screen.getByText('On')).toBeTruthy()
    expect(screen.getByText(/10 of 10 recovery codes left/)).toBeTruthy()
  })

  it('turns off only with the password and a code', async () => {
    let status = ON
    const calls = stubApi({
      'GET /api/v1/auth/mfa': () => json(status),
      'POST /api/v1/auth/mfa/disable': () => {
        status = OFF
        return new Response(null, { status: 204 })
      },
    })
    render(<TwoFactorCard />)
    fireEvent.click(await screen.findByRole('button', { name: 'Turn off' }))
    const submit = screen.getByRole('button', { name: 'Turn off' })
    expect((submit as HTMLButtonElement).disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('Confirm with your password'), { target: { value: 'my-Passw0rd!' } })
    fireEvent.change(screen.getByLabelText('Code from your authenticator app'), { target: { value: '654321' } })
    fireEvent.click(submit)
    expect(await screen.findByRole('button', { name: 'Set up two-factor authentication' })).toBeTruthy()
    expect(calls.find((c) => c.url.endsWith('/mfa/disable'))?.body).toEqual({ current_password: 'my-Passw0rd!', code: '654321' })
  })

  it('warns when few recovery codes are left', async () => {
    stubApi({ 'GET /api/v1/auth/mfa': () => json({ ...ON, recovery_codes_remaining: 2 }) })
    render(<TwoFactorCard />)
    expect(await screen.findByText(/2 of 10 recovery codes left -- create new ones soon/)).toBeTruthy()
  })
})
