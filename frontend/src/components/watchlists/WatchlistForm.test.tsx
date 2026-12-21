import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { WatchlistForm } from './WatchlistForm'
import { describeConditions } from './watchlistFormat'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('WatchlistForm', () => {
  it('sends normalized conditions and reports the saved watchlist', async () => {
    const posted: unknown[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes('/sources')) {
        return Promise.resolve(new Response(JSON.stringify({ items: [{ id: 's1', name: 'Perimeter feed' }], total: 1, page: 1, page_size: 100 })))
      }
      posted.push(JSON.parse(String(init?.body)))
      return Promise.resolve(new Response(JSON.stringify({ id: 'w1', ...(posted[0] as object) }), { status: 201 }))
    }))
    const onSaved = vi.fn()
    render(<WatchlistForm onSaved={onSaved} onClose={() => undefined} />)
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: ' Gate watch ' } })
    fireEvent.change(screen.getByLabelText(/Keywords/), { target: { value: 'north gate' } })
    fireEvent.click(screen.getByRole('checkbox', { name: 'high' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'critical' }))
    fireEvent.change(screen.getByLabelText(/Event types/), { target: { value: 'perimeter_motion, , vehicle_track' } })
    await screen.findByRole('option', { name: 'Perimeter feed' })
    fireEvent.change(screen.getByLabelText('Source'), { target: { value: 's1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create watchlist' }))
    await waitFor(() => expect(onSaved).toHaveBeenCalled())
    expect(posted[0]).toEqual({
      name: 'Gate watch', keywords: 'north gate', priorities: ['critical', 'high'],
      event_types: ['perimeter_motion', 'vehicle_track'], source_id: 's1', is_active: true,
    })
  })

  it('describes conditions in words', () => {
    expect(describeConditions({ keywords: 'gate', priorities: ['high', 'critical'], event_types: [], source_id: 's1' }, 'Feed')).toEqual([
      'mentions “gate”', 'priority high or critical', 'from Feed',
    ])
  })
})
