import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { PasskeysCard } from './PasskeysCard'

const KEY = { id: 'p1', name: 'Work laptop', created_at: '2026-12-01T10:00:00Z', last_used_at: null, backed_up: true }

function stub(list: unknown[]) {
  const calls: { method: string; path: string; body: unknown }[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input).replace(/^.*\/api\/v1/, '')
    calls.push({ method: init?.method ?? 'GET', path, body: init?.body ? JSON.parse(String(init.body)) : null })
    if (path === '/auth/passkeys' && (init?.method ?? 'GET') === 'GET') return Promise.resolve(new Response(JSON.stringify(list)))
    if (path === '/auth/passkeys/options') {
      return Promise.resolve(new Response(JSON.stringify({ challenge_id: 'c1', options: {
        challenge: 'AQID', rp: { id: 'localhost', name: 'AEGIS' }, user: { id: 'CQ', name: 'a', displayName: 'A' }, pubKeyCredParams: [] } })))
    }
    if (path === '/auth/passkeys') return Promise.resolve(new Response(JSON.stringify({ ...KEY, id: 'p2', name: 'Desk key' }), { status: 201 }))
    if (path.endsWith('/remove')) return Promise.resolve(new Response(null, { status: 204 }))
    return Promise.resolve(new Response(JSON.stringify({ ...KEY, name: 'Renamed' })))
  }))
  return calls
}

beforeEach(() => {
  vi.stubGlobal('PublicKeyCredential', function PublicKeyCredential() {})
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('PasskeysCard', () => {
  it('asks for the authenticator app first', () => {
    stub([])
    render(<PasskeysCard mfaOn={false} />)
    expect(screen.getByText(/Turn on two-factor authentication above first/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Add a passkey' })).toBeNull()
  })

  it('adds a passkey through the browser and the server', async () => {
    const calls = stub([])
    const create = vi.fn(async () => ({
      id: 'AQI', rawId: new Uint8Array([1, 2]).buffer, type: 'public-key', authenticatorAttachment: 'platform',
      response: { clientDataJSON: new Uint8Array([3]).buffer, attestationObject: new Uint8Array([6]).buffer, getTransports: () => ['internal'] },
      getClientExtensionResults: () => ({}),
    }))
    Object.defineProperty(navigator, 'credentials', { value: { create, get: vi.fn() }, configurable: true })
    render(<PasskeysCard mfaOn />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add a passkey' }))
    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: 'Desk key' } })
    fireEvent.change(screen.getByLabelText('Confirm with your password'), { target: { value: 'pw' } })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByText('Added “Desk key”. Use it the next time you sign in.')).toBeTruthy()
    expect(create).toHaveBeenCalledTimes(1)
    const added = calls.find((c) => c.method === 'POST' && c.path === '/auth/passkeys')!
    expect(added.body).toMatchObject({ challenge_id: 'c1', name: 'Desk key', credential: { rawId: 'AQI', response: { attestationObject: 'Bg' } } })
  })

  it('says nothing alarming when the person cancels the browser prompt', async () => {
    stub([])
    Object.defineProperty(navigator, 'credentials', {
      value: { create: vi.fn(async () => { throw new DOMException('cancelled', 'NotAllowedError') }), get: vi.fn() }, configurable: true,
    })
    render(<PasskeysCard mfaOn />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add a passkey' }))
    fireEvent.change(screen.getByLabelText('Confirm with your password'), { target: { value: 'pw' } })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByText('Cancelled: no passkey was added.')).toBeTruthy()
  })

  it('lists, renames and removes passkeys', async () => {
    const calls = stub([KEY])
    render(<PasskeysCard mfaOn />)
    const list = await screen.findByRole('list', { name: 'Your passkeys' })
    expect(list.textContent).toContain('Work laptop')
    expect(list.textContent).toContain('synced passkey')
    expect(list.textContent).toContain('last used never')

    fireEvent.click(screen.getByRole('button', { name: 'Rename Work laptop' }))
    fireEvent.change(screen.getByLabelText('New name'), { target: { value: 'Renamed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Renamed to “Renamed”.')).toBeTruthy()

    fireEvent.click(await screen.findByRole('button', { name: 'Remove Work laptop' }))
    fireEvent.change(screen.getByLabelText('Confirm with your password'), { target: { value: 'pw' } })
    fireEvent.click(screen.getByRole('button', { name: 'Remove passkey' }))
    expect(await screen.findByText('Removed “Work laptop”.')).toBeTruthy()
    await waitFor(() => expect(calls.some((c) => c.path === '/auth/passkeys/p1/remove' && (c.body as { current_password: string }).current_password === 'pw')).toBe(true))
  })
})
