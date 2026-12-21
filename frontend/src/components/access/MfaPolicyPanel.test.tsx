import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MfaPolicyPanel } from './MfaPolicyPanel'
import type { SecurityPolicy } from '../../types/api'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

const POLICY: SecurityPolicy = {
  mfa_required_roles: ['administrator'],
  coverage: [
    { role: 'administrator', required: true, active_users: 2, enrolled: 1 },
    { role: 'analyst', required: false, active_users: 5, enrolled: 2 },
    { role: 'investigator', required: false, active_users: 0, enrolled: 0 },
    { role: 'viewer', required: false, active_users: 1, enrolled: 1 },
  ],
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function stub(put: (roles: string[]) => Response) {
  const puts: string[][] = []
  vi.stubGlobal('fetch', vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === 'PUT') {
      const roles = JSON.parse(String(init.body)).mfa_required_roles as string[]
      puts.push(roles)
      return Promise.resolve(put(roles))
    }
    return Promise.resolve(json(POLICY))
  }))
  return puts
}

describe('MfaPolicyPanel', () => {
  it('shows coverage per role and warns how many people a change sends to setup', async () => {
    const puts = stub((roles) => json({ ...POLICY, mfa_required_roles: roles }))
    render(<MfaPolicyPanel myRole="administrator" />)
    const admin = await screen.findByRole('checkbox', { name: /administrator/i })
    expect((admin as HTMLInputElement).checked).toBe(true)
    expect(screen.getByText('1 must set it up')).toBeTruthy()
    expect(screen.getByText('2 of 5 have it on')).toBeTruthy()
    expect(screen.getByText('No active users')).toBeTruthy()
    expect(screen.getByText('(your role)')).toBeTruthy()
    const save = screen.getByRole('button', { name: 'Save policy' }) as HTMLButtonElement
    expect(save.disabled).toBe(true)

    fireEvent.click(screen.getByRole('checkbox', { name: /analyst/i }))
    expect(screen.getByText('Saving will send 3 people to the setup screen.')).toBeTruthy()
    fireEvent.click(save)
    await waitFor(() => expect(screen.getByText('Policy saved.')).toBeTruthy())
    expect(puts).toEqual([['administrator', 'analyst']])
  })

  it('shows the server refusal and keeps the unsaved choice', async () => {
    stub(() => json({ detail: 'Turn on two-factor sign-in for your own account (My account) before requiring it of your role.' }, 409))
    render(<MfaPolicyPanel myRole="administrator" />)
    fireEvent.click(await screen.findByRole('checkbox', { name: /viewer/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Save policy' }))
    expect(await screen.findByText(/before requiring it of your role/)).toBeTruthy()
    expect((screen.getByRole('checkbox', { name: /viewer/i }) as HTMLInputElement).checked).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Undo changes' }))
    expect((screen.getByRole('checkbox', { name: /viewer/i }) as HTMLInputElement).checked).toBe(false)
  })
})
