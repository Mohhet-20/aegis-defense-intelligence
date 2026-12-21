import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { BriefingTab } from './BriefingTab'
import { CaseRequirementsCard } from './CaseRequirementsCard'
import { parseTerms, trendText, weightLabel } from './warningDisplay'
import { WarningsPage } from '../../pages/WarningsPage'
import { WarningProblemPage } from '../../pages/WarningProblemPage'
import { RequirementsPage } from '../../pages/RequirementsPage'
import { CompareInvestigationsPage } from '../../pages/CompareInvestigationsPage'

const authState = vi.hoisted(() => ({ user: { id: 'me', role: 'analyst' } as { id: string; role: string } }))
vi.mock('../../context/auth', () => ({ useAuth: () => ({ user: authState.user }) }))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  authState.user = { id: 'me', role: 'analyst' }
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
    if (code === 204) return Promise.resolve(new Response(null, { status: 204 }))
    return Promise.resolve(new Response(JSON.stringify(code >= 400 ? { detail: 'Not allowed' } : hit ?? []), { status: code }))
  }))
}
const at = (path: string, route: string, el: React.ReactNode) =>
  render(<MemoryRouter initialEntries={[path]}><Routes><Route path={route} element={el} /><Route path="*" element={<p>elsewhere</p>} /></Routes></MemoryRouter>)

const COUNTS = { not_observed: 1, possible: 1, observed: 0, confirmed: 1 }
const PROBLEM = { id: 'p1', title: 'Perimeter probing', description: 'Coordinated tests of the fence', indicator_count: 3, counts: COUNTS,
  percent: 58, level: 'high', trend: 25, last_change_at: '2026-12-01T10:00:00Z', created_at: '2026-11-01T00:00:00Z' }
const IND = (over: object) => ({ id: 'i1', title: 'Drone overflight', description: '', weight: 3, status: 'confirmed', investigation_id: null,
  investigation_title: null, investigation_hidden: false, changed_at: '2026-12-01T10:00:00Z', changed_by: 'Me Analyst', ...over })
const DETAIL = { ...PROBLEM, indicators: [IND({}), IND({ id: 'i2', title: 'Fence cut', weight: 2, status: 'possible', investigation_id: 'c1', investigation_title: 'Gate 3' }),
  IND({ id: 'i3', title: 'Recon vehicle', weight: 1, status: 'not_observed', changed_at: null, changed_by: null, investigation_hidden: true })],
  events: [{ id: 'e1', indicator_id: 'i1', indicator_title: 'Drone overflight', from_status: 'observed', to_status: 'confirmed', note: 'Second camera', user_name: 'Me Analyst', created_at: '2026-12-01T10:00:00Z' }] }

describe('warning display helpers', () => {
  it('words the trend, the weight and the terms', () => {
    expect(trendText(0)).toBe('No change in 7 days')
    expect(trendText(1)).toBe('Up 1 point in 7 days')
    expect(trendText(-12)).toBe('Down 12 points in 7 days')
    expect(weightLabel(3)).toBe('Critical')
    expect(parseTerms('Op Nightjar, codeword\n codeword ,,')).toEqual(['Op Nightjar', 'codeword'])
  })
})

describe('WarningsPage', () => {
  it('shows each problem with its level, trend and indicator counts', async () => {
    stub([], { '/warnings': [PROBLEM] })
    at('/warnings', '/warnings', <WarningsPage />)
    expect(await screen.findByRole('link', { name: 'Perimeter probing' })).toBeTruthy()
    expect(screen.getByText('High')).toBeTruthy()
    expect(screen.getByText(/58% of weighted indicators seen/)).toBeTruthy()
    expect(screen.getByText('Up 25 points in 7 days')).toBeTruthy()
    expect(within(screen.getByLabelText('Indicators of Perimeter probing')).getByText('Confirmed 1')).toBeTruthy()
  })

  it('creates a problem and opens it', async () => {
    const calls: Call[] = []
    stub(calls, { '/warnings': [], 'POST /warnings': { ...PROBLEM, id: 'p9' } })
    at('/warnings', '/warnings', <WarningsPage />)
    await screen.findByText(/No warning problems yet/)
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Insider leak' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create' }))
    await screen.findByText('elsewhere')
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ title: 'Insider leak', description: '' })
  })

  it('hides the create form from viewers', async () => {
    authState.user = { id: 'v', role: 'viewer' }
    stub([], { '/warnings': [PROBLEM] })
    at('/warnings', '/warnings', <WarningsPage />)
    await screen.findByRole('link', { name: 'Perimeter probing' })
    expect(screen.queryByRole('form', { name: 'New warning problem' })).toBeNull()
  })
})

describe('WarningProblemPage', () => {
  it('puts indicators in status columns and records a status change with a note', async () => {
    const calls: Call[] = []
    const after = { ...DETAIL, level: 'critical', percent: 75, indicators: DETAIL.indicators.map((i) => (i.id === 'i2' ? { ...i, status: 'confirmed' } : i)) }
    stub(calls, { '/warnings/p1': DETAIL, 'PUT /warnings/p1/indicators/i2/status': after })
    at('/warnings/p1', '/warnings/:problemId', <WarningProblemPage />)
    const confirmed = await screen.findByRole('region', { name: 'Confirmed' })
    expect(within(confirmed).getByText('Drone overflight')).toBeTruthy()
    const possible = screen.getByRole('region', { name: 'Possible' })
    expect(within(possible).getByRole('link', { name: 'Gate 3' }).getAttribute('href')).toBe('/investigations/c1')
    expect(screen.getByText('Linked to a restricted case.')).toBeTruthy()
    expect(within(screen.getByLabelText('Indicator changes')).getByText(/Second camera/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Update Fence cut' }))
    const form = screen.getByRole('form', { name: 'Update Fence cut' })
    fireEvent.change(within(form).getByLabelText('Status'), { target: { value: 'confirmed' } })
    fireEvent.change(within(form).getByLabelText(/What changed/), { target: { value: 'Patrol saw it' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Record' }))
    await waitFor(() => expect(screen.getByText(/75% of weighted indicators seen/)).toBeTruthy())
    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ status: 'confirmed', note: 'Patrol saw it' })
    expect(within(screen.getByRole('region', { name: 'Confirmed' })).getByText('Fence cut')).toBeTruthy()
  })

  it('adds an indicator with its weight', async () => {
    const calls: Call[] = []
    stub(calls, { '/warnings/p1': DETAIL, 'POST /warnings/p1/indicators': { ...DETAIL, indicators: [...DETAIL.indicators, IND({ id: 'i4', title: 'Chatter spike', weight: 1, status: 'not_observed' })] } })
    at('/warnings/p1', '/warnings/:problemId', <WarningProblemPage />)
    const form = await screen.findByRole('form', { name: 'Add an indicator' })
    fireEvent.change(within(form).getByLabelText(/What would you expect to see/), { target: { value: 'Chatter spike' } })
    fireEvent.change(within(form).getByLabelText('Weight'), { target: { value: '1' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add indicator' }))
    expect(await screen.findByText('Chatter spike')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ title: 'Chatter spike', weight: 1 })
  })
})

const REQ = (over: object) => ({ id: 'r1', code: 'PIR-1', question: 'Who is probing the depot?', priority: 1, status: 'open', ltiov: '2026-12-01',
  owner_user_id: 'me', owner_name: 'Me Analyst', answer: '', overdue: true, created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-01T00:00:00Z',
  cases: [{ id: 'c1', title: 'Gate 3', status: 'open', priority: 'high' }], hidden_cases: 1, ...over })

describe('RequirementsPage', () => {
  it('summarises the requirements and flags the ones past their LTIOV', async () => {
    stub([], { '/requirements': [REQ({}), REQ({ id: 'r2', code: 'PIR-2', overdue: false, ltiov: null, cases: [], hidden_cases: 0, status: 'answered', answer: 'A local crew.' })] })
    at('/requirements', '/requirements', <RequirementsPage />)
    expect((await screen.findAllByText('Who is probing the depot?')).length).toBe(2)
    expect(screen.getByText(/Past its LTIOV/)).toBeTruthy()
    expect(screen.getByText('+1 restricted')).toBeTruthy()
    expect(screen.getByText('A local crew.')).toBeTruthy()
    const summary = screen.getByLabelText('Requirement summary')
    expect(within(summary).getByText('Past their LTIOV').nextSibling?.textContent).toBe('1')
  })

  it('answers a requirement and links a case', async () => {
    const calls: Call[] = []
    stub(calls, {
      '/requirements': [REQ({ cases: [], hidden_cases: 0 })],
      'PATCH /requirements/r1': REQ({}),
      '/investigations?page=1&page_size=10&q=gate&sort_by=updated_at&sort_dir=desc': { items: [{ id: 'c7', title: 'Gate 7' }], total: 1, page: 1, page_size: 10 },
      'POST /requirements/r1/links': REQ({}),
    })
    at('/requirements', '/requirements', <RequirementsPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Edit, answer or link cases for PIR-1' }))
    const form = screen.getByRole('form', { name: 'Edit PIR-1' })
    fireEvent.change(within(form).getByLabelText('Status'), { target: { value: 'answered' } })
    fireEvent.change(within(form).getByLabelText('Answer'), { target: { value: 'A local crew.' } })
    fireEvent.change(screen.getByLabelText('Link a case'), { target: { value: 'gate' } })
    fireEvent.click(screen.getByRole('button', { name: 'Find cases' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Link Gate 7' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url === '/requirements/r1/links')).toBe(true))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ investigation_id: 'c7' })
  })

  it('creates a requirement owned by the author', async () => {
    const calls: Call[] = []
    stub(calls, { '/requirements': [], 'POST /requirements': REQ({ code: 'PIR-3' }) })
    at('/requirements', '/requirements', <RequirementsPage />)
    await screen.findByText(/No requirements yet/)
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Is the insider still active?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(screen.getByText('PIR-3 created.')).toBeTruthy())
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ question: 'Is the insider still active?', priority: 2, ltiov: null, owner_user_id: 'me' })
  })
})

describe('CaseRequirementsCard', () => {
  it('lists the requirements a case answers and hides itself when there are none', async () => {
    stub([], { '/investigations/c1/requirements': [{ id: 'r1', code: 'PIR-1', question: 'Who?', priority: 1, status: 'open', ltiov: '2026-12-01', overdue: true }] })
    const { unmount } = render(<MemoryRouter><CaseRequirementsCard investigationId="c1" /></MemoryRouter>)
    expect(await screen.findByText('PIR-1')).toBeTruthy()
    expect(screen.getByText('Past its LTIOV')).toBeTruthy()
    unmount()
    stub([], { '/investigations/c2/requirements': [] })
    const { container } = render(<MemoryRouter><CaseRequirementsCard investigationId="c2" /></MemoryRouter>)
    await waitFor(() => expect(container.textContent).toBe(''))
  })
})

const BRIEF = { investigation_id: 'c1', title: 'Gate 3', generated_at: '2026-12-01T10:00:00Z', markdown: '# Gate 3',
  sections: [{ key: 'bluf', heading: 'Bottom line', lines: ['Probing is likely deliberate.'] }, { key: 'tasks', heading: 'Open tasks', lines: [] }] }

describe('BriefingTab', () => {
  it('previews redactions as bars with a spoken label and counts', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/briefing': BRIEF, 'POST /investigations/c1/briefing/redact': {
      pieces: [{ text: 'Seen by ', category: null }, { text: 'Olu Investigator', category: 'person' }, { text: '.', category: null }],
      counts: [{ category: 'person', label: 'Names of people', count: 1 }], redacted_text: 'Seen by [REDACTED PERSON].' } })
    render(<MemoryRouter><BriefingTab investigationId="c1" canExport={false} /></MemoryRouter>)
    expect(await screen.findByText('Probing is likely deliberate.')).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Open tasks' })).getByText('Nothing recorded.')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Download/ })).toBeNull()
    fireEvent.click(screen.getByLabelText('Coordinates'))
    fireEvent.change(screen.getByLabelText(/Other terms/), { target: { value: 'Nightjar, Nightjar' } })
    fireEvent.click(screen.getByRole('button', { name: 'Preview redaction' }))
    const preview = await screen.findByLabelText('Redacted briefing preview')
    expect(preview.textContent).toContain('[redacted person]')
    expect(preview.textContent).not.toContain('Olu')
    expect(screen.getByText('Preview ready: 1 redaction.')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ categories: ['person', 'email', 'phone', 'coordinates'], terms: ['Nightjar'], export: false })
  })

  it('downloads the redacted text when the user may export', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/briefing': BRIEF, 'POST /investigations/c1/briefing/redact': { pieces: [], counts: [], redacted_text: 'clean' } })
    const create = vi.fn(() => 'blob:x')
    const revoke = vi.fn()
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke }))
    render(<MemoryRouter><BriefingTab investigationId="c1" canExport /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('button', { name: 'Download redacted (.md)' }))
    await waitFor(() => expect(screen.getByText('Briefing downloaded with 0 redactions.')).toBeTruthy())
    expect(create).toHaveBeenCalled()
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ export: true })
  })
})

const CMP = {
  cases: [
    { id: 'a', title: 'Gate 3', status: 'open', priority: 'high', due_date: null, created_at: '2026-11-01T00:00:00Z', assigned_user_id: 'me', assignee_name: 'Me Analyst',
      tags: ['depot', 'drone'], health_score: 80, health_grade: 'watch', idle_days: 2, evidence: [{ id: 'e1', title: 'Camera still', grade: 'B2' }], record_count: 3,
      hypotheses: 2, leading_hypothesis: 'Local crew', requirements: [{ id: 'r1', code: 'PIR-1' }], people: [{ id: 'me', name: 'Me Analyst' }] },
    { id: 'b', title: 'Gate 7', status: 'in_progress', priority: 'normal', due_date: '2026-12-20', created_at: '2026-11-05T00:00:00Z', assigned_user_id: null, assignee_name: null,
      tags: ['depot'], health_score: 50, health_grade: 'at_risk', idle_days: 20, evidence: [], record_count: 0, hypotheses: 0, leading_hypothesis: null,
      requirements: [{ id: 'r1', code: 'PIR-1' }], people: [] },
  ],
  shared: { tags: ['depot'], evidence: [], records: [], people: [], requirements: [{ id: 'r1', code: 'PIR-1' }] },
}

describe('CompareInvestigationsPage', () => {
  it('asks for cases and does not fetch with fewer than two', async () => {
    const calls: Call[] = []
    stub(calls, {})
    at('/investigations/compare?ids=a', '/investigations/compare', <CompareInvestigationsPage />)
    expect(await screen.findByText(/Pick two or three cases/)).toBeTruthy()
    expect(calls.length).toBe(0)
  })

  it('shows the cases side by side with shared items marked', async () => {
    stub([], { '/investigations/compare?ids=a%2Cb': CMP })
    at('/investigations/compare?ids=a,b', '/investigations/compare', <CompareInvestigationsPage />)
    expect(await screen.findByRole('link', { name: 'Gate 3' })).toBeTruthy()
    const table = screen.getByRole('table')
    expect(within(table).getAllByText('(shared)', { exact: false }).length).toBeGreaterThanOrEqual(3)
    expect(within(table).getByText('Unassigned')).toBeTruthy()
    expect(within(table).getByText('Leading: Local crew')).toBeTruthy()
    expect(screen.getByText('What these cases share')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Remove Gate 7 from the comparison' }))
    expect(await screen.findByText(/Pick two or three cases/)).toBeTruthy()
  })
})
