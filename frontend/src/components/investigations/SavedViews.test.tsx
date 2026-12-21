import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { SavedViews } from './SavedViews'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const KEYS = ['q', 'status', 'priority', 'show', 'sort'] as const
const view = (id: string, name: string, query: string) => ({ id, page: 'investigations', name, query, created_at: '', updated_at: '' })

function stub(initial: ReturnType<typeof view>[]) {
  let views = initial
  const calls: { method: string; url: string; body?: unknown }[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    if (method === 'POST') {
      const b = JSON.parse(String(init?.body))
      const v = view('new', b.name, b.query)
      views = [...views, v]
      return Promise.resolve(new Response(JSON.stringify(v), { status: 201 }))
    }
    if (method === 'DELETE') {
      views = views.filter((v) => !url.endsWith(v.id))
      return Promise.resolve(new Response(null, { status: 204 }))
    }
    return Promise.resolve(new Response(JSON.stringify(views)))
  }))
  return calls
}

const renderAt = (search: string) =>
  render(<MemoryRouter><SavedViews page="investigations" path="/investigations" search={search} keys={KEYS} /></MemoryRouter>)

describe('SavedViews', () => {
  it('links each view and marks the one matching the current filters', async () => {
    stub([view('v1', 'Urgent open', 'priority=urgent&status=open'), view('v2', 'Following', 'show=following')])
    renderAt('status=open&priority=urgent&page=2')
    const list = await screen.findByRole('list', { name: 'Saved views' })
    const urgent = await within(list).findByRole('link', { name: 'Urgent open' })
    expect(urgent.getAttribute('href')).toBe('/investigations?priority=urgent&status=open')
    expect(urgent.getAttribute('aria-current')).toBe('true')
    expect(within(list).getByRole('link', { name: 'Following' }).getAttribute('aria-current')).toBeNull()
  })

  it('saves the current filters under a name and deletes a view', async () => {
    const calls = stub([])
    renderAt('show=following&sort=due_date%3Aasc&page=4')
    expect(await screen.findByText(/None yet/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Save current view' }))
    fireEvent.change(screen.getByLabelText('View name'), { target: { value: 'My due list' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect((await screen.findByRole('status')).textContent).toBe('Saved view “My due list”.')
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ page: 'investigations', name: 'My due list', query: 'show=following&sort=due_date%3Aasc' })
    fireEvent.click(await screen.findByRole('button', { name: 'Delete view My due list' }))
    await waitFor(() => expect(screen.getByRole('status').textContent).toBe('Deleted view “My due list”.'))
    await waitFor(() => expect(screen.queryByRole('link', { name: 'My due list' })).toBeNull())
  })
})
