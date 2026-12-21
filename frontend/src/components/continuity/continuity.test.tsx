import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { CaseHealthCard } from './CaseHealthCard'
import { DecisionLogCard } from './DecisionLogCard'
import { HandoverCard } from './HandoverCard'
import { PendingHandoversCard } from './PendingHandoversCard'
import { caseTabLink, idleText, ringDash } from './healthDisplay'
import { StaleCasesPage } from '../../pages/StaleCasesPage'
import { WorkloadPage } from '../../pages/WorkloadPage'

const authState = vi.hoisted(() => ({ user: { id: 'me', role: 'analyst' } as { id: string; role: string } }))
vi.mock('../../context/auth', () => ({ useAuth: () => ({ user: authState.user }) }))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

type Call = { method: string; url: string; body?: unknown }
function stub(calls: Call[], routes: Record<string, unknown>, status: Record<string, number> = {}) {
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    const key = `${method} ${url}`
    const code = status[key] ?? status[url] ?? 200
    const hit = routes[key] ?? routes[url]
    return Promise.resolve(new Response(JSON.stringify(code >= 400 ? { detail: 'Forbidden' } : hit ?? []), { status: code }))
  }))
}
const wrap = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>)
const PEOPLE = [{ id: 'me', username: 'me', display_name: 'Me Analyst' }, { id: 'u2', username: 'olu', display_name: 'Olu Investigator' }]

describe('CaseHealthCard', () => {
  it('shows the score, grade and each deduction with a link to fix it', async () => {
    stub([], { '/investigations/c1/health': { score: 45, grade: 'at_risk', idle_days: 20, last_activity_at: '2026-01-01T00:00:00Z', factors: [
      { key: 'overdue', impact: -25, label: 'Overdue', detail: 'Due 3 day(s) ago.', tab: 'overview' },
      { key: 'open_challenges', impact: -10, label: 'Unanswered challenges', detail: '1 waiting.', tab: 'analysis' },
    ] } })
    wrap(<CaseHealthCard investigationId="c1" />)
    expect(await screen.findByText('At risk')).toBeTruthy()
    expect(screen.getByText(/45 out of 100/)).toBeTruthy()
    const list = screen.getByLabelText('What lowers the score')
    expect(within(list).getByText('-25')).toBeTruthy()
    expect(screen.getByRole('link', { name: /Open Analysis to fix: Unanswered challenges/ }).getAttribute('href')).toBe('/investigations/c1?tab=analysis')
    expect(screen.getByText(/Idle 20 days/)).toBeTruthy()
  })
})

describe('DecisionLogCard', () => {
  const D = (over: object) => ({ id: 'd1', title: 'Scope', decision: 'Gate 3 only', rationale: 'Badge log', alternatives: 'All gates', status: 'active',
    decided_by_user_id: 'me', supersedes_id: null, superseded_by_id: null, reversed_reason: '', reversed_by_user_id: null, reversed_at: null, created_at: '2026-01-01T00:00:00Z', ...over })

  it('lists decisions with their links and records one that supersedes another', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/decisions': [D({ id: 'd2', decision: 'Gates 3 and 4', supersedes_id: 'd1' }), D({ status: 'superseded', superseded_by_id: 'd2' })] })
    wrap(<DecisionLogCard investigationId="c1" editable people={PEOPLE} />)
    await screen.findAllByText('Gates 3 and 4')
    expect(screen.getByText('In force')).toBeTruthy()
    expect(screen.getByText('Superseded')).toBeTruthy()
    expect(screen.getByText('Replaced by')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Supersede: Scope' }))
    expect((screen.getByLabelText('Decision about') as HTMLInputElement).value).toBe('Scope')
    fireEvent.change(screen.getByLabelText('What was decided'), { target: { value: 'All gates' } })
    fireEvent.click(screen.getByRole('button', { name: 'Record decision' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ title: 'Scope', decision: 'All gates', rationale: '', alternatives: '', supersedes_id: 'd2' }))
  })

  it('reverses with a reason', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/decisions': [D({})] })
    wrap(<DecisionLogCard investigationId="c1" editable people={PEOPLE} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Reverse: Scope' }))
    fireEvent.change(screen.getByLabelText('Why is it reversed?'), { target: { value: 'Wrong gate' } })
    fireEvent.click(screen.getByRole('button', { name: 'Reverse decision' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')).toEqual({ method: 'POST', url: '/investigations/c1/decisions/d1/reverse', body: { reason: 'Wrong gate' } }))
  })
})

describe('HandoverCard', () => {
  const H = { id: 'h1', investigation_id: 'c1', from_user_id: 'u2', to_user_id: 'me', summary: 'Insider is the lead', next_steps: 'Interview guard',
    open_questions: '', risks: 'Logs rotate', snapshot: { health_score: 70, open_tasks: 2, leading_hypothesis: 'Insider' }, reassigned: true,
    status: 'pending', acknowledged_at: null, ack_note: '', created_at: '2026-01-01T00:00:00Z' }

  it('lets the recipient acknowledge a pending handover and shows its snapshot', async () => {
    authState.user = { id: 'me', role: 'analyst' }
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/handovers': [H] })
    const onChanged = vi.fn()
    wrap(<HandoverCard investigationId="c1" editable people={PEOPLE} onChanged={onChanged} />)
    const box = await screen.findByLabelText('Handover waiting for acknowledgement')
    expect(within(box).getByText('Leading hypothesis: Insider')).toBeTruthy()
    expect(within(box).getByText('2 open tasks')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Hand over this case' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Cancel handover' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Note for the sender (optional)'), { target: { value: 'On it' } })
    fireEvent.click(screen.getByRole('button', { name: 'Acknowledge handover' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
    expect(calls.find((c) => c.method === 'POST')).toEqual({ method: 'POST', url: '/investigations/c1/handovers/h1/acknowledge', body: { note: 'On it' } })
  })

  it('writes a handover to someone else', async () => {
    authState.user = { id: 'me', role: 'analyst' }
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/handovers': [] })
    wrap(<HandoverCard investigationId="c1" editable people={PEOPLE} onChanged={() => {}} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Hand over this case' }))
    const select = screen.getByLabelText('Hand over to') as HTMLSelectElement
    expect([...select.options].map((o) => o.text)).toEqual(['Choose a person', 'Olu Investigator'])
    fireEvent.change(select, { target: { value: 'u2' } })
    fireEvent.change(screen.getByLabelText('Where the case stands'), { target: { value: 'Ready for interviews' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send handover' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ to_user_id: 'u2', summary: 'Ready for interviews', next_steps: '', open_questions: '', risks: '', reassign: true }))
  })
})

describe('oversight pages', () => {
  it('stale cases: summary, ordering and threshold', async () => {
    const calls: Call[] = []
    const report = { days: 14, total: 2, in_progress: 5, buckets: { '14_29': 1, '30_59': 0, '60_plus': 1 }, items: [
      { id: 'a', title: 'Older', status: 'open', priority: 'urgent', due_date: null, assigned_user_id: null, assignee_name: null, last_activity_at: '2026-01-01T00:00:00Z', idle_days: 65, health_score: 40, health_grade: 'at_risk' },
      { id: 'b', title: 'Old', status: 'open', priority: 'normal', due_date: null, assigned_user_id: 'me', assignee_name: 'Me', last_activity_at: '2026-01-01T00:00:00Z', idle_days: 20, health_score: 85, health_grade: 'healthy' },
    ] }
    stub(calls, { '/investigations/stale?days=14': report, '/investigations/stale?days=30': { ...report, items: [] } })
    wrap(<StaleCasesPage />)
    const list = await screen.findByLabelText('Stale cases')
    expect(within(list).getAllByRole('link').map((l) => l.textContent)).toEqual(['Older', 'Old'])
    expect(screen.getByText('of 5 in progress')).toBeTruthy()
    expect(screen.getByText('No owner')).toBeTruthy()
    fireEvent.change(screen.getByRole('combobox'), { target: { value: '30' } })
    await waitFor(() => expect(calls.some((c) => c.url === '/investigations/stale?days=30')).toBe(true))
  })

  it('workload: rows per person with an unassigned row, and a message for viewers', async () => {
    const row = { open_cases: 2, by_priority: { urgent: 1, high: 0, normal: 1, low: 0 }, overdue_cases: 1, due_this_week: 0, at_risk_cases: 1, stale_cases: 0, open_tasks: 3, overdue_tasks: 1, pending_handovers: 0 }
    stub([], { '/investigations/workload': { people: [{ ...row, user_id: 'me', name: 'Me Analyst', role: 'analyst' }], unassigned: { ...row, open_cases: 1 }, stale_days: 14, totals: { open_cases: 3, open_tasks: 3 } } })
    wrap(<WorkloadPage />)
    expect(await screen.findByRole('rowheader', { name: 'Unassigned' })).toBeTruthy()
    expect(screen.getByText('Me Analyst')).toBeTruthy()
    expect(screen.getAllByText('Urgent 1, High 0, Normal 1, Low 0').length).toBe(2)
    cleanup()
    const calls: Call[] = []
    stub(calls, {}, { '/investigations/workload': 403 })
    authState.user = { id: 'v', role: 'viewer' }
    wrap(<WorkloadPage />)
    expect(await screen.findByText(/for people who manage investigations/)).toBeTruthy()
    expect(calls).toEqual([])
    authState.user = { id: 'me', role: 'analyst' }
  })

  it('pending handovers card renders only when there are some', async () => {
    stub([], { '/handovers/pending': [{ id: 'h', investigation_id: 'c1', investigation_title: 'Gate breach', from_name: 'Olu', summary: 'Brief', created_at: '2026-01-01T00:00:00Z' }] })
    wrap(<PendingHandoversCard />)
    expect((await screen.findByRole('link', { name: 'Gate breach' })).getAttribute('href')).toBe('/investigations/c1?tab=continuity')
    cleanup()
    stub([], { '/handovers/pending': { not: 'a list' } })
    const { container } = wrap(<PendingHandoversCard />)
    await new Promise((r) => setTimeout(r, 10))
    expect(container.textContent).toBe('')
  })
})

describe('helpers', () => {
  it('ring, links and idle text', () => {
    expect(ringDash(null, 26).startsWith('0.00 ')).toBe(true)
    expect(ringDash(100, 10)).toBe('62.83 62.83')
    expect(caseTabLink('x', 'overview')).toBe('/investigations/x')
    expect(caseTabLink('x', 'notes')).toBe('/investigations/x?tab=notes')
    expect(idleText(0)).toBe('Active today')
    expect(idleText(1)).toBe('Idle 1 day')
  })
})
