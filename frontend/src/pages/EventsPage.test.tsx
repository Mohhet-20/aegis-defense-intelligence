import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { EventsPage } from './EventsPage'

vi.mock('../context/auth', () => ({
  useAuth: () => ({ user: { role: 'analyst' }, loading: false }),
}))

const EVENT = { id: 'e1', title: 'Motion at the north gate', event_type: 'perimeter_motion', priority: 'high',
  observed_at: '2026-12-01T10:00:00Z', data_origin: 'external_source' }

function Where() {
  const l = useLocation()
  return <div data-testid="where">{l.pathname + l.search}</div>
}

function stub() {
  const lists: URLSearchParams[] = []
  const posted: unknown[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://x')
    if (url.pathname.endsWith('/sources')) {
      return Promise.resolve(new Response(JSON.stringify({ items: [{ id: 's1', name: 'Perimeter feed' }], total: 1, page: 1, page_size: 100 })))
    }
    if (url.pathname.endsWith('/watchlists')) {
      posted.push(JSON.parse(String(init?.body)))
      return Promise.resolve(new Response(JSON.stringify({ id: 'w9', ...(posted[0] as object) }), { status: 201 }))
    }
    lists.push(url.searchParams)
    return Promise.resolve(new Response(JSON.stringify({ items: [EVENT], total: 1, page: 1, page_size: 20 })))
  }))
  return { lists, posted }
}

const renderAt = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/events" element={<><EventsPage /><Where /></>} />
      </Routes>
    </MemoryRouter>,
  )

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('EventsPage', () => {
  it('reads its filters from the URL, so drill-down links and bookmarks work', async () => {
    const { lists } = stub()
    renderAt('/events?q=north+gate&priority=high&page=2')
    await screen.findByText('Motion at the north gate')
    const last = lists[lists.length - 1]
    expect(last.get('q')).toBe('north gate')
    expect(last.get('priority')).toBe('high')
    expect(last.get('page')).toBe('2')
    expect((screen.getByLabelText('Keywords') as HTMLInputElement).value).toBe('north gate')
    expect(screen.getByRole('status').textContent).toBe('1 event matches these filters')
  })

  it('puts a typed search in the URL after a pause and starts again at page 1', async () => {
    const { lists } = stub()
    renderAt('/events?page=3')
    await screen.findByText('Motion at the north gate')
    fireEvent.change(screen.getByLabelText('Keywords'), { target: { value: '  convoy ' } })
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/events?q=convoy'))
    await waitFor(() => expect(lists[lists.length - 1].get('q')).toBe('convoy'))
    expect(lists[lists.length - 1].get('page')).toBe('1')
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByTestId('where').textContent).toBe('/events')
  })

  it('turns the current search into a watchlist', async () => {
    const { posted } = stub()
    renderAt('/events?q=north+gate&priority=high&source_id=s1&event_type=perimeter_motion')
    await screen.findByText('Motion at the north gate')
    await screen.findByRole('option', { name: 'Perimeter feed' })
    fireEvent.click(screen.getByRole('button', { name: 'Watch this search' }))
    const dialog = await screen.findByRole('dialog', { name: 'New watchlist' })
    expect((screen.getByLabelText('Name') as HTMLInputElement).value).toBe('north gate · high · perimeter_motion · Perimeter feed')
    expect(dialog).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Create watchlist' }))
    await screen.findByText(/new events that match will appear under the bell/)
    expect(posted[0]).toMatchObject({
      keywords: 'north gate', priorities: ['high'], event_types: ['perimeter_motion'], source_id: 's1',
    })
    expect(screen.getByRole('link', { name: 'Open the watchlist' }).getAttribute('href')).toBe('/watchlists/w9')
  })

  it('offers no watch button without a condition a watchlist can hold', async () => {
    stub()
    renderAt('/events?data_origin=synthetic_demo')
    await screen.findByText('Motion at the north gate')
    expect(screen.queryByRole('button', { name: 'Watch this search' })).toBeNull()
  })
})
