import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { PinnedNotesCard } from './PinnedNotesCard'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const note = (id: string, body: string, pinned_at: string | null) => ({ id, body, pinned_at, note_kind: 'observed_fact', created_at: '2026-12-01T10:00:00Z' })

describe('PinnedNotesCard', () => {
  it('shows only pinned notes, latest pin first', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify([
      note('n1', 'Old pin', '2026-12-01T10:00:00Z'), note('n2', 'Not pinned', null), note('n3', 'New pin', '2026-12-02T10:00:00Z'),
    ])))))
    render(<MemoryRouter><PinnedNotesCard investigationId="a" /></MemoryRouter>)
    const list = await screen.findByRole('list', { name: 'Pinned notes' })
    expect(within(list).getAllByRole('listitem').map((li) => li.querySelector('p')?.textContent)).toEqual(['New pin', 'Old pin'])
  })

  it('renders nothing when no note is pinned', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify([note('n2', 'Not pinned', null)])))))
    const { container } = render(<MemoryRouter><PinnedNotesCard investigationId="a" /></MemoryRouter>)
    await new Promise((r) => setTimeout(r, 20))
    expect(container.textContent).toBe('')
  })
})
