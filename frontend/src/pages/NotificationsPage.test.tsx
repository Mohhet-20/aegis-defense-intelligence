import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { NotificationsPage } from './NotificationsPage'
import type { AppNotification } from '../types/api'

const NOTE = (over: Partial<AppNotification>): AppNotification => ({
  id: 'n1', kind: 'watchlist_match', title: 'Gate watch: Motion at north gate', body: 'perimeter_motion',
  link: '/events/e1', watchlist_id: 'w1', event_id: 'e1', created_at: new Date().toISOString(), read_at: null, ...over,
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('NotificationsPage', () => {
  it('marks account-security notices and shows their whole text', async () => {
    const long = 'From Firefox on macOS. If this was not you, change your password and sign out your other sessions under My Account.'
    const calls: string[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${String(input).replace(/^.*\/api\/v1/, '')}`)
      if (String(input).includes('/read')) return Promise.resolve(new Response(null, { status: 204 }))
      return Promise.resolve(new Response(JSON.stringify([
        NOTE({ id: 's1', kind: 'security_new_sign_in', title: 'New sign-in to your account', body: long, link: '/account', watchlist_id: null, event_id: null }),
        NOTE({ id: 'w1' }),
      ])))
    }))
    render(<MemoryRouter><NotificationsPage /></MemoryRouter>)
    const link = await screen.findByRole('link', { name: 'Unread: New sign-in to your account' })
    expect(link.getAttribute('href')).toBe('/account')
    expect(screen.getAllByText('Account security', { selector: 'span' })).toHaveLength(1)
    const body = screen.getByText(long)
    expect(body.className).not.toContain('truncate')
    expect(screen.getByText('perimeter_motion').className).toContain('truncate')
    fireEvent.click(screen.getAllByRole('button', { name: 'Mark read' })[0])
    await waitFor(() => expect(calls).toContain('POST /notifications/s1/read'))
  })
})

describe('NotificationsPage filters', () => {
  it('asks the server for one category at a time and marks investigation notices', async () => {
    const urls: string[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      urls.push(String(input).replace(/^.*\/api\/v1/, ''))
      return Promise.resolve(new Response(JSON.stringify([
        NOTE({ id: 'i1', kind: 'investigation_mention', title: 'Demo Analyst mentioned you in “Harbour gate”', body: 'Can you check @investigator', link: '/investigations/x?tab=notes', watchlist_id: null, event_id: null }),
      ])))
    }))
    render(<MemoryRouter><NotificationsPage /></MemoryRouter>)
    await screen.findByText('Investigation')
    expect(screen.getByRole('button', { name: 'All' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Investigations' }))
    await waitFor(() => expect(urls[urls.length - 1]).toBe('/notifications?unread=false&limit=100&category=investigation'))
    expect(screen.getByRole('button', { name: 'Investigations' }).getAttribute('aria-pressed')).toBe('true')
    expect(urls[0]).toBe('/notifications?unread=false&limit=100')
  })
})

describe('NotificationsPage stale answers', () => {
  it('keeps the list for the filter selected last even if an earlier request answers later', async () => {
    let releaseFirst: (r: Response) => void = () => undefined
    let n = 0
    vi.stubGlobal('fetch', vi.fn(() => {
      n += 1
      if (n === 1) return new Promise<Response>((resolve) => { releaseFirst = resolve })
      return Promise.resolve(new Response(JSON.stringify([
        NOTE({ id: 'i1', kind: 'investigation_mention', title: 'Mentioned you', link: '/investigations/x', watchlist_id: null, event_id: null }),
      ])))
    }))
    render(<MemoryRouter><NotificationsPage /></MemoryRouter>)
    fireEvent.click(screen.getByRole('button', { name: 'Investigations' }))
    await screen.findByText('Mentioned you')
    releaseFirst(new Response(JSON.stringify([NOTE({ id: 'w9', title: 'Stale watchlist match' })])))
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.queryByText('Stale watchlist match')).toBeNull()
    expect(screen.getByText('Mentioned you')).toBeTruthy()
  })
})
