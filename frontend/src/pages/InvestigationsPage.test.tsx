import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { InvestigationsPage } from './InvestigationsPage'

const authState = vi.hoisted(() => ({ role: 'viewer' }))
vi.mock('../context/auth', () => ({
  useAuth: () => ({ user: { id: 'u1', role: authState.role }, loading: false }),
}))

function Location() {
  return <output data-testid="search">{useLocation().search}</output>
}

function stubLists(lists: string[]) {
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    if (url.startsWith('/investigations?')) {
      lists.push(url)
      return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 })))
    }
    return Promise.resolve(new Response(JSON.stringify({ total: 0, by_status: {}, open_by_priority: {}, open_review_questions: 0, review_questions_assigned_to_me: 0, recent_activity: [] })))
  }))
}

afterEach(() => {
  authState.role = 'viewer'
  cleanup()
  vi.unstubAllGlobals()
})

describe('InvestigationsPage scope', () => {
  it('narrows the list to cases assigned to, reviewed or followed by you', async () => {
    const lists: string[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const url = String(input).replace(/^.*\/api\/v1/, '')
      if (url.startsWith('/investigations?')) {
        lists.push(url)
        return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 })))
      }
      return Promise.resolve(new Response(JSON.stringify({ total: 0, by_status: {}, open_by_priority: {}, open_review_questions: 0, review_questions_assigned_to_me: 0, recent_activity: [] })))
    }))
    render(<MemoryRouter><InvestigationsPage /></MemoryRouter>)
    await screen.findByText('No investigations match these filters.')
    const show = screen.getByLabelText('Show')

    fireEvent.change(show, { target: { value: 'following' } })
    await screen.findByText('You follow no investigation yet. Open one and choose Follow.')
    expect(lists[lists.length - 1]).toContain('followed_by_me=true')

    fireEvent.change(show, { target: { value: 'assigned' } })
    await waitFor(() => expect(lists[lists.length - 1]).toContain('assigned_user_id=u1'))
    fireEvent.change(show, { target: { value: 'reviewing' } })
    await waitFor(() => expect(lists[lists.length - 1]).toContain('reviewer_user_id=u1'))
    expect(lists[0]).not.toMatch(/followed_by_me|assigned_user_id|reviewer_user_id/)
  })
})

describe('InvestigationsPage address', () => {
  it('reads filters from the address and writes changes back, ignoring unknown values', async () => {
    const lists: string[] = []
    stubLists(lists)
    render(
      <MemoryRouter initialEntries={['/investigations?show=following&sort=due_date:asc&status=bogus&page=0']}>
        <InvestigationsPage />
        <Location />
      </MemoryRouter>,
    )
    await screen.findByText('You follow no investigation yet. Open one and choose Follow.')
    expect(lists[0]).toContain('followed_by_me=true')
    expect(lists[0]).toContain('sort_by=due_date&sort_dir=asc')
    expect(lists[0]).toContain('page=1')
    expect(lists[0]).not.toContain('status=')
    expect((screen.getByLabelText('Sort') as HTMLSelectElement).value).toBe('due_date:asc')

    fireEvent.change(screen.getByLabelText('Priority'), { target: { value: 'urgent' } })
    await waitFor(() => expect(lists[lists.length - 1]).toContain('priority=urgent'))
    const search = new URLSearchParams(screen.getByTestId('search').textContent ?? '')
    expect(search.get('priority')).toBe('urgent')
    expect(search.get('show')).toBe('following')
    expect(search.has('page')).toBe(false)

    fireEvent.change(screen.getByLabelText('Sort'), { target: { value: 'created_at:desc' } })
    await waitFor(() => expect(new URLSearchParams(screen.getByTestId('search').textContent ?? '').has('sort')).toBe(false))
  })
})

describe('InvestigationsPage templates', () => {
  it('previews a template and sends it with the new investigation', async () => {
    const posts: string[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input).replace(/^.*\/api\/v1/, '')
      if (url === '/investigations/templates') {
        return Promise.resolve(new Response(JSON.stringify([
          { key: 'sensor_fault', name: 'Sensor fault or data gap', description: 'A sensor stopped reporting.', priority: 'high', tags: ['sensor'], purpose: 'Find out.', tasks: ['Identify the sensor', 'Check its health'], source: 'built_in', id: null },
          { key: 'org:t1', name: 'Drone sighting', description: '', priority: 'urgent', tags: [], purpose: '', tasks: [], source: 'organization', id: 't1' },
        ])))
      }
      if (init?.method === 'POST') {
        posts.push(String(init.body))
        return Promise.resolve(new Response(JSON.stringify({ id: 'new1' }), { status: 201 }))
      }
      if (url.startsWith('/investigations?')) return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 })))
      return Promise.resolve(new Response(JSON.stringify({ total: 0, by_status: {}, open_by_priority: {}, open_review_questions: 0, review_questions_assigned_to_me: 0, recent_activity: [] })))
    }))
    authState.role = 'analyst'
    render(<MemoryRouter><InvestigationsPage /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('button', { name: 'New investigation' }))
    const start = await screen.findByLabelText('Start from')
    await screen.findByRole('option', { name: 'Sensor fault or data gap' })
    expect(screen.getByRole('group', { name: 'Your organization' }).textContent).toBe('Drone sighting')
    expect(screen.getByRole('group', { name: 'Built-in' }).textContent).toBe('Sensor fault or data gap')
    fireEvent.change(start, { target: { value: 'org:t1' } })
    expect(screen.getByText('Sets the priority only.')).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Starter tasks' })).toBeNull()
    fireEvent.change(start, { target: { value: 'sensor_fault' } })
    expect(screen.getByText('Adds tags sensor, a purpose and these tasks:')).toBeTruthy()
    const tasks = screen.getByRole('list', { name: 'Starter tasks' })
    expect(tasks.textContent).toContain('Identify the sensor')
    expect((screen.getByLabelText('Priority', { selector: 'form select' }) as HTMLSelectElement).value).toBe('high')
    fireEvent.change(screen.getByRole('textbox', { name: 'Title' }), { target: { value: 'Mast 3 silent' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create' }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(JSON.parse(posts[0])).toMatchObject({ title: 'Mast 3 silent', template: 'sensor_fault', priority: 'high' })
  })
})

describe('InvestigationsPage bulk actions', () => {
  const row = (id: string, title: string) => ({ id, title, status: 'open', priority: 'normal', due_date: null, tags: [], is_restricted: false, updated_at: '2026-12-01T10:00:00Z' })

  function stubWithRows(posts: unknown[]) {
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input).replace(/^.*\/api\/v1/, '')
      if (url === '/investigations/bulk-update') {
        posts.push(JSON.parse(String(init?.body)))
        return Promise.resolve(new Response(JSON.stringify({ updated: ['a'], unchanged: [], skipped: [{ id: 'b', reason: 'archived' }] })))
      }
      if (url.startsWith('/investigations?')) {
        return Promise.resolve(new Response(JSON.stringify({ items: [row('a', 'Harbour gate'), row('b', 'Mast 3')], total: 2, page: 1, page_size: 20 })))
      }
      return Promise.resolve(new Response(JSON.stringify({ total: 0, by_status: {}, open_by_priority: {}, open_review_questions: 0, review_questions_assigned_to_me: 0, recent_activity: [] })))
    }))
  }

  it('is not offered to viewers', async () => {
    stubWithRows([])
    render(<MemoryRouter><InvestigationsPage /></MemoryRouter>)
    expect(await screen.findByRole('link', { name: 'Harbour gate' })).toBeTruthy()
    expect(screen.queryByRole('checkbox', { name: 'Select Harbour gate' })).toBeNull()
    expect(screen.queryByLabelText('Select all on this page')).toBeNull()
  })

  it('selects cases, applies one change and reports what happened', async () => {
    authState.role = 'analyst'
    const posts: unknown[] = []
    stubWithRows(posts)
    render(<MemoryRouter><InvestigationsPage /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select Harbour gate' }))
    const bar = screen.getByRole('group', { name: 'Bulk actions' })
    expect(bar.textContent).toContain('1 investigation selected')
    fireEvent.click(screen.getByLabelText('Select all on this page'))
    expect(bar.textContent).toContain('2 investigations selected')
    fireEvent.change(screen.getByLabelText('Change'), { target: { value: 'priority' } })
    fireEvent.change(screen.getByLabelText('New value'), { target: { value: 'urgent' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ investigation_ids: ['a', 'b'], priority: 'urgent' })
    expect((await screen.findByText(/^Updated 1 investigation\./)).textContent).toBe('Updated 1 investigation. Skipped 1 (archived).')
    await waitFor(() => expect(screen.queryByRole('group', { name: 'Bulk actions' })).toBeNull())
  })
})

describe('InvestigationsPage task progress and export', () => {
  it('shows task progress per case and offers CSV export to roles that may export', async () => {
    const urls: string[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const url = String(input).replace(/^.*\/api\/v1/, '')
      urls.push(url)
      if (url.startsWith('/investigations/task-progress')) return Promise.resolve(new Response(JSON.stringify({ a: { open: 1, done: 3 } })))
      if (url.startsWith('/investigations?')) {
        const row = (id: string, title: string) => ({ id, title, status: 'open', priority: 'normal', due_date: null, tags: [], is_restricted: false, updated_at: '2026-12-01T10:00:00Z' })
        return Promise.resolve(new Response(JSON.stringify({ items: [row('a', 'Harbour gate'), row('b', 'Mast 3')], total: 2, page: 1, page_size: 20 })))
      }
      return Promise.resolve(new Response(JSON.stringify({ total: 0, by_status: {}, open_by_priority: {}, open_review_questions: 0, review_questions_assigned_to_me: 0, recent_activity: [] })))
    }))
    authState.role = 'investigator'
    render(<MemoryRouter><InvestigationsPage /></MemoryRouter>)
    expect(await screen.findByText('3 of 4 done')).toBeTruthy()
    expect(urls).toContain('/investigations/task-progress?ids=a%2Cb')
    expect(screen.getByRole('button', { name: 'Export CSV' })).toBeTruthy()
    cleanup()
    authState.role = 'viewer'
    render(<MemoryRouter><InvestigationsPage /></MemoryRouter>)
    await screen.findAllByText('Harbour gate')
    expect(screen.queryByRole('button', { name: 'Export CSV' })).toBeNull()
  })
})
