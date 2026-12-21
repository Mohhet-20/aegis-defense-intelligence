import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { NotificationBell } from './NotificationBell'
import { relativeTime } from './relativeTime'
import type { AppNotification } from '../../types/api'

const NOTE = (over: Partial<AppNotification> = {}): AppNotification => ({
  id: 'n1', kind: 'watchlist_match', title: 'Gate watch: Motion at north gate', body: 'perimeter_motion',
  link: '/events/e1', watchlist_id: 'w1', event_id: 'e1', created_at: new Date().toISOString(), read_at: null, ...over,
})

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>
}

function stub(unread: number, list: AppNotification[]) {
  const calls: string[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    calls.push(`${init?.method ?? 'GET'} ${url.replace(/^.*\/api\/v1/, '')}`)
    if (url.includes('/unread-count')) return Promise.resolve(new Response(JSON.stringify({ unread })))
    if (url.includes('/read-all')) return Promise.resolve(new Response(JSON.stringify({ unread: 0 })))
    if (url.endsWith('/read')) return Promise.resolve(new Response(null, { status: 204 }))
    return Promise.resolve(new Response(JSON.stringify(list)))
  }))
  return calls
}

const renderBell = () =>
  render(
    <MemoryRouter>
      <NotificationBell />
      <Routes>
        <Route path="*" element={<Where />} />
      </Routes>
    </MemoryRouter>,
  )

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('NotificationBell', () => {
  it('announces the unread count, opens the list, and opening an item marks it read', async () => {
    const calls = stub(2, [NOTE(), NOTE({ id: 'n2', title: 'Older', read_at: '2026-12-01T00:00:00Z' })])
    renderBell()
    const bell = await screen.findByRole('button', { name: 'Notifications, 2 unread' })
    expect(bell.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(bell)
    expect(bell.getAttribute('aria-expanded')).toBe('true')
    const item = await screen.findByRole('button', { name: /^Unread:\s+Gate watch: Motion at north gate\s+perimeter_motion\s+just now$/ })
    fireEvent.click(item)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/events/e1'))
    expect(calls).toContain('POST /notifications/n1/read')
    expect(screen.getByRole('button', { name: 'Notifications, 1 unread' })).toBeTruthy()
  })

  it('marks all as read, and closes on Escape returning focus to the bell', async () => {
    const calls = stub(1, [NOTE()])
    renderBell()
    const bell = await screen.findByRole('button', { name: 'Notifications, 1 unread' })
    fireEvent.click(bell)
    fireEvent.click(await screen.findByRole('button', { name: 'Mark all as read' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Notifications' })).toBeTruthy())
    expect(calls).toContain('POST /notifications/read-all')
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('region', { name: 'Recent notifications' })).toBeNull()
    expect(document.activeElement).toBe(bell)
  })

  it('points to watchlists when there is nothing yet', async () => {
    stub(0, [])
    renderBell()
    fireEvent.click(await screen.findByRole('button', { name: 'Notifications' }))
    expect(await screen.findByRole('link', { name: 'watchlist' })).toBeTruthy()
  })
})

describe('relativeTime', () => {
  const now = Date.parse('2026-12-14T12:00:00Z')
  it.each([
    ['2026-12-14T11:59:40Z', 'just now'],
    ['2026-12-14T11:55:00Z', '5 min ago'],
    ['2026-12-14T09:00:00Z', '3 h ago'],
    ['2026-12-12T12:00:00Z', '2 d ago'],
  ])('%s -> %s', (iso, expected) => expect(relativeTime(iso, now)).toBe(expected))
})
