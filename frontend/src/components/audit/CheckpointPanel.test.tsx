import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { CheckpointPanel } from './CheckpointPanel'

const KEY = { algorithm: 'Ed25519', key_id: 'abcd1234abcd1234', public_key: 'PUBKEY', public_key_pem: '' }

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function stub(verdict: object) {
  const bodies: unknown[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input).endsWith('/public-key')) return Promise.resolve(new Response(JSON.stringify(KEY)))
    bodies.push(JSON.parse(String(init?.body)))
    return Promise.resolve(new Response(JSON.stringify(verdict)))
  }))
  return bodies
}

describe('CheckpointPanel', () => {
  it('verifies a pasted checkpoint and says plainly when history was rewritten', async () => {
    const bodies = stub({ valid: false, signature_valid: true, issued_by_this_server: true, history_matches: false, chain_intact: true,
      current_head_seq: 9, detail: 'Link 4 has a different hash than when the checkpoint was issued: history before the checkpoint was rewritten.' })
    render(<CheckpointPanel />)
    expect(await screen.findByText('PUBKEY')).toBeTruthy()
    fireEvent.click(screen.getByText('Or paste a checkpoint'))
    fireEvent.change(screen.getByLabelText('Checkpoint JSON'), { target: { value: '{"head_seq": 4}' } })
    fireEvent.click(screen.getByRole('button', { name: 'Verify pasted checkpoint' }))
    const status = await screen.findByRole('status')
    expect(status.textContent).toMatch(/^Not verified\. Link 4 has a different hash/)
    expect(bodies).toEqual([{ head_seq: 4 }])
  })

  it('rejects text that is not JSON without calling the server', async () => {
    const bodies = stub({})
    render(<CheckpointPanel />)
    fireEvent.click(screen.getByText('Or paste a checkpoint'))
    fireEvent.change(screen.getByLabelText('Checkpoint JSON'), { target: { value: 'not json' } })
    fireEvent.click(screen.getByRole('button', { name: 'Verify pasted checkpoint' }))
    expect(await screen.findByText(/That is not valid JSON/)).toBeTruthy()
    expect(bodies).toEqual([])
  })
})
