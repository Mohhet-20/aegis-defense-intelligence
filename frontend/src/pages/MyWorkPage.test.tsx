import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { MyWorkPage } from './MyWorkPage'
import { rememberCase } from '../components/work/recentCases'

const authState = vi.hoisted(() => ({ role: 'analyst' }))
vi.mock('../context/auth', () => ({ useAuth: () => ({ user: { id: 'me', role: authState.role }, loading: false }) }))

const EMPTY = { assigned: [], assigned_total: 0, to_review: [], to_review_total: 0, questions: [], questions_total: 0, following: [], following_total: 0 }
const CASE = { id: 'i1', title: 'Harbour gate', status: 'active', priority: 'urgent', is_restricted: true, updated_at: '2026-12-01T10:00:00Z' }

function stub(body: unknown) {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify(body)))))
}
const renderPage = () => render(<MemoryRouter><MyWorkPage /></MemoryRouter>)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
  authState.role = 'analyst'
})

describe('MyWorkPage', () => {
  it('says when nothing is waiting', async () => {
    stub(EMPTY)
    renderPage()
    expect(await screen.findByText('Nothing is waiting for you.')).toBeTruthy()
    expect(screen.getByText('No open review questions are assigned to you.')).toBeTruthy()
  })

  it('lists questions with a link to the notes tab, and cases, with totals', async () => {
    stub({
      ...EMPTY,
      assigned: [CASE], assigned_total: 60,
      questions: [{ note_id: 'n1', investigation_id: 'i1', investigation_title: 'Harbour gate', body: 'Is the van the same one?', author_name: 'Demo Analyst', created_at: '2026-12-01T10:00:00Z' }],
      questions_total: 1,
    })
    renderPage()
    expect(await screen.findByText('61 items are waiting for you across investigations.')).toBeTruthy()
    const q = screen.getByRole('list', { name: 'Questions for you' })
    expect(within(q).getByText('Is the van the same one?')).toBeTruthy()
    expect(within(q).getByRole('link', { name: 'Harbour gate' }).getAttribute('href')).toBe('/investigations/i1?tab=notes')
    const assigned = screen.getByRole('list', { name: 'Assigned to you' })
    expect(within(assigned).getByRole('link', { name: 'Harbour gate' }).getAttribute('href')).toBe('/investigations/i1')
    expect(within(assigned).getByText('restricted')).toBeTruthy()
    expect(screen.getByText('Showing the first 1 of 60.')).toBeTruthy()
  })

  it('lists followed cases without counting them as waiting', async () => {
    stub({ ...EMPTY, following: [CASE], following_total: 1 })
    renderPage()
    expect(await screen.findByText('Nothing is waiting for you.')).toBeTruthy()
    const followed = screen.getByRole('list', { name: 'Following' })
    expect(within(followed).getByRole('link', { name: 'Harbour gate' }).getAttribute('href')).toBe('/investigations/i1')
  })

  it('says how many assigned cases are overdue and shows due dates in words', async () => {
    stub({ ...EMPTY, assigned: [{ ...CASE, due_date: '2001-01-01' }], assigned_total: 1, overdue_total: 1 })
    renderPage()
    expect(await screen.findByText('1 item is waiting for you across investigations.', { exact: false })).toBeTruthy()
    expect(screen.getByRole('link', { name: '1 assigned case is overdue.' }).getAttribute('href')).toBe('/investigations?show=assigned&sort=due_date:asc')
    expect(within(screen.getByRole('list', { name: 'Assigned to you' })).getByText(/^Overdue by \d+ days$/)).toBeTruthy()
  })

  it('lists tasks for you and counts them as waiting', async () => {
    stub({ ...EMPTY, tasks: [{ task_id: 't1', investigation_id: 'i1', investigation_title: 'Harbour gate', title: 'Pull gate logs', due_date: null, created_at: '2026-12-01T10:00:00Z' }], tasks_total: 1 })
    renderPage()
    expect(await screen.findByText('1 item is waiting for you across investigations.')).toBeTruthy()
    const tasks = screen.getByRole('list', { name: 'Tasks for you' })
    expect(within(tasks).getByText('Pull gate logs')).toBeTruthy()
    expect(within(tasks).getByRole('link', { name: 'Harbour gate' }).getAttribute('href')).toBe('/investigations/i1')
  })

  it('marks a task done from the list', async () => {
    const calls: { url: string; init?: RequestInit }[] = []
    const work = { ...EMPTY, tasks: [{ task_id: 't1', investigation_id: 'i1', investigation_title: 'Harbour gate', title: 'Pull gate logs', due_date: null, created_at: '2026-12-01T10:00:00Z' }], tasks_total: 1 }
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), init })
      return Promise.resolve(new Response(JSON.stringify(init?.method === 'PATCH' ? { id: 't1' } : work)))
    }))
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark done: Pull gate logs' }))
    expect((await screen.findByText('Marked “Pull gate logs” done.')).getAttribute('role')).toBe('status')
    const patch = calls.find((c) => c.init?.method === 'PATCH')
    expect(patch?.url).toMatch(/\/investigations\/i1\/tasks\/t1$/)
    expect(JSON.parse(String(patch?.init?.body))).toEqual({ done: true })
    expect(screen.queryByText('Pull gate logs')).toBeNull()
    expect(screen.getByText('Nothing is waiting for you.')).toBeTruthy()
  })

  it('does not offer Mark done to viewers', async () => {
    authState.role = 'viewer'
    stub({ ...EMPTY, tasks: [{ task_id: 't1', investigation_id: 'i1', investigation_title: 'Harbour gate', title: 'Pull gate logs', due_date: null, created_at: '2026-12-01T10:00:00Z' }], tasks_total: 1 })
    renderPage()
    expect(await screen.findByText('Pull gate logs')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Mark done/ })).toBeNull()
  })

  it('lists recently viewed cases from this browser', async () => {
    rememberCase('me', { id: 'i9', title: 'Mast 3 silent' })
    stub(EMPTY)
    renderPage()
    const recent = await screen.findByRole('list', { name: 'Recently viewed' })
    expect(within(recent).getByRole('link', { name: 'Mast 3 silent' }).getAttribute('href')).toBe('/investigations/i9')
  })
})
