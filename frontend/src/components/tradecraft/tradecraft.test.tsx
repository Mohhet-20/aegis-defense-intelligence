import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ChronologyTab } from './ChronologyTab'
import { JudgmentsCard } from './JudgmentsCard'
import { ReliabilityDiagram } from './ReliabilityDiagram'
import { brierWords, hoursText, localToIso, overconfidenceWords, termFor } from './tradecraftDisplay'
import { CalibrationPage } from '../../pages/CalibrationPage'
import { CollectionPage } from '../../pages/CollectionPage'

const authState = vi.hoisted(() => ({ user: { id: 'me', role: 'analyst' } as { id: string; role: string } }))
vi.mock('../../context/auth', () => ({ useAuth: () => ({ user: authState.user }) }))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  authState.user = { id: 'me', role: 'analyst' }
})

type Call = { method: string; url: string; body?: unknown }
function stub(calls: Call[], routes: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    const hit = routes[`${method} ${url}`] ?? routes[url]
    return Promise.resolve(new Response(JSON.stringify(hit ?? []), { status: 200 }))
  }))
}
const wrap = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe('tradecraft display helpers', () => {
  it('maps probabilities to ICD 203 terms and words the scores', () => {
    expect(termFor(50)).toBe('roughly even chance')
    expect(termFor(55)).toBe('likely')
    expect(termFor(80)).toBe('very likely')
    expect(termFor(2)).toBe('almost no chance')
    expect(brierWords(0.05)).toBe('Excellent')
    expect(brierWords(0.3)).toBe('No better than always saying 50%')
    expect(overconfidenceWords(12)).toBe('Overconfident by 12 points')
    expect(overconfidenceWords(-7)).toBe('Underconfident by 7 points')
    expect(overconfidenceWords(2)).toBe('Well calibrated')
    expect(hoursText(27.5)).toBe('27.5 hours')
    expect(hoursText(72)).toBe('3 days')
    expect(localToIso('2026-03-01T22:00')).toBe('2026-03-01T22:00:00Z')
  })
})

const J = (over: object) => ({ id: 'j1', investigation_id: 'c1', statement: 'The crew will return', probability: 70, term: 'likely', confidence: 'moderate',
  resolve_by: '2026-01-01', status: 'open', outcome: null, outcome_note: '', resolved_at: null, resolved_by_name: null, author_user_id: 'me',
  author_name: 'Me Analyst', revisions: [{ probability: 60, confidence: 'moderate', at: '', by: 'me', reason: '' }, { probability: 70, confidence: 'moderate', at: '', by: 'me', reason: '' }],
  overdue: true, brier: null, created_at: '2026-01-01T00:00:00Z', ...over })

describe('JudgmentsCard', () => {
  it('shows open and settled judgments with their history and score', async () => {
    stub([], { '/investigations/c1/judgments': [J({}), J({ id: 'j2', statement: 'Insider involved', status: 'resolved', outcome: false, brier: 0.49, revisions: [] })] })
    wrap(<JudgmentsCard investigationId="c1" editable />)
    const open = await screen.findByRole('list', { name: 'Open judgments' })
    expect(within(open).getByText('likely')).toBeTruthy()
    expect(within(open).getByText(/revised 60% → 70%/)).toBeTruthy()
    expect(within(open).getByText(/outcome due since 2026-01-01/)).toBeTruthy()
    const settled = screen.getByRole('list', { name: 'Settled judgments' })
    expect(within(settled).getByText('It did not happen')).toBeTruthy()
    expect(within(settled).getByText(/Brier 0.490/)).toBeTruthy()
    expect(within(settled).queryByRole('button', { name: /Resolve/ })).toBeNull()
  })

  it('records a judgment with the live term and resolves one', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/judgments': [J({})], 'POST /investigations/c1/judgments': J({}), 'POST /investigations/c1/judgments/j1/resolve': J({ status: 'resolved' }) })
    wrap(<JudgmentsCard investigationId="c1" editable />)
    const form = await screen.findByRole('form', { name: 'New judgment' })
    fireEvent.change(within(form).getByLabelText('We judge that…'), { target: { value: 'They will strike again' } })
    fireEvent.change(within(form).getByLabelText(/Probability: 60%/), { target: { value: '85' } })
    expect(within(form).getByText('Probability: 85% (very likely)')).toBeTruthy()
    fireEvent.click(within(form).getByRole('button', { name: 'Record judgment' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url === '/investigations/c1/judgments')).toBe(true))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ statement: 'They will strike again', probability: 85, confidence: 'moderate', resolve_by: null })

    fireEvent.click(screen.getByRole('button', { name: 'Resolve: The crew will return' }))
    const rf = screen.getByRole('form', { name: 'Resolve: The crew will return' })
    expect((within(rf).getByRole('button', { name: 'Record outcome' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(within(rf).getByLabelText('It happened / it was true'))
    fireEvent.click(within(rf).getByRole('button', { name: 'Record outcome' }))
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/resolve'))).toBe(true))
    expect(calls.find((c) => c.url.endsWith('/resolve'))?.body).toEqual({ outcome: true, note: '' })
  })
})

const BINS = Array.from({ length: 10 }, (_, k) => ({ from: k * 10 + 1, to: Math.min((k + 1) * 10, 99), n: 0, mean_probability: null, observed: null }))
const withData = BINS.map((b) => (b.from === 81 ? { ...b, n: 3, mean_probability: 90, observed: 66.7 } : b.from === 1 ? { ...b, n: 1, mean_probability: 10, observed: 0 } : b))

describe('ReliabilityDiagram', () => {
  it('describes the points in its label and switches to a table', () => {
    render(<ReliabilityDiagram bins={withData} label="Everyone" />)
    expect(screen.getByRole('img').getAttribute('aria-label')).toContain('81–90%: 3 judged, 66.7% happened')
    fireEvent.click(screen.getByRole('button', { name: 'Show as table' }))
    const row = screen.getByRole('row', { name: /81–90%/ })
    expect(within(row).getByText('66.7%')).toBeTruthy()
  })
})

const SCORE = (over: object) => ({ n: 6, brier: 0.12, skill: 0.4, base_rate: 50, overconfidence: 8, reliable: false, bins: withData, ...over })

describe('CalibrationPage', () => {
  it('shows the scores, the analysts and the judgments due', async () => {
    stub([], {
      '/judgments/calibration': { organization: SCORE({}), mine: SCORE({ n: 0, brier: null, skill: null, overconfidence: null, base_rate: null }),
        people: [{ user_id: 'me', name: 'Me Analyst', n: 6, brier: 0.12, skill: 0.4, base_rate: 50, overconfidence: 8, reliable: false }],
        by_confidence: [{ confidence: 'low', n: 0, brier: null }, { confidence: 'moderate', n: 2, brier: 0.2 }, { confidence: 'high', n: 4, brier: 0.08 }],
        open: 3, min_reliable: 10 },
      '/judgments/awaiting': [{ ...J({}), investigation_title: 'Gate 3' }],
    })
    wrap(<CalibrationPage />)
    expect((await screen.findAllByText('0.120')).length).toBe(2)
    expect(screen.getByText('Good')).toBeTruthy()
    expect(screen.getByText('Overconfident by 8 points', { selector: 'div' })).toBeTruthy()
    expect(screen.getByText(/Only 6 resolved judgments/)).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Calibration by analyst' })).getByText('Me Analyst')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Gate 3' }).getAttribute('href')).toBe('/investigations/c1?tab=analysis')
    fireEvent.click(screen.getByRole('radio', { name: 'Mine' }))
    expect(screen.getByText('No resolved judgments yet')).toBeTruthy()
  })

  it('does not fetch for viewers', async () => {
    authState.user = { id: 'v', role: 'viewer' }
    const calls: Call[] = []
    stub(calls, {})
    wrap(<CalibrationPage />)
    expect(await screen.findByText(/for people who make key judgments/)).toBeTruthy()
    expect(calls.length).toBe(0)
  })
})

const E = (over: object) => ({ id: 'e1', title: 'Van seen', detail: '', starts_at: '2026-03-01T22:00:00Z', ends_at: null, certainty: 'confirmed',
  actors: ['Red van'], location: 'North Gate', evidence_id: null, evidence_title: null, evidence_hidden: false, created_at: '', ...over })
const CHRON = {
  entries: [E({ id: 'e0', title: 'Mensah at depot', starts_at: '2026-03-01T21:30:00Z', ends_at: '2026-03-01T22:30:00Z', certainty: 'reported', actors: ['Red van'], location: 'East Depot' }),
    E({}), E({ id: 'e2', title: 'Fence cut', starts_at: '2026-03-03T02:00:00Z', certainty: 'inferred', actors: [] })],
  conflicts: [{ a_id: 'e0', b_id: 'e1', actors: ['Red van'], locations: ['East Depot', 'North Gate'], kind: 'tension', message: 'Red van placed at East Depot and at North Gate at overlapping times.' }],
  gaps: [{ after_id: 'e1', before_id: 'e2', from: '2026-03-01T22:30:00Z', to: '2026-03-03T02:00:00Z', hours: 27.5 }],
  unsupported: ['e2'], span: { from: '2026-03-01T21:30:00Z', to: '2026-03-03T02:00:00Z' },
}

describe('ChronologyTab', () => {
  it('lists entries with conflicts, gaps and unsupported inferences', async () => {
    stub([], { '/investigations/c1/chronology': CHRON, '/investigations/c1/evidence': [] })
    wrap(<ChronologyTab investigationId="c1" editable={false} />)
    const list = await screen.findByRole('list', { name: 'Chronology entries' })
    expect(within(list).getAllByText(/Tension with/).length).toBe(2)
    expect(within(list).getByText(/27.5 hours with nothing recorded/)).toBeTruthy()
    expect(within(list).getByText('Inferred, with no evidence behind it.')).toBeTruthy()
    expect(within(list).getByText(/(sometime between)/)).toBeTruthy()
    expect(screen.getByText(/1 conflict/)).toBeTruthy()
    expect(screen.queryByRole('form', { name: 'Add a chronology entry' })).toBeNull()
  })

  it('adds an entry with actors split and times in UTC', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/chronology': { ...CHRON, entries: [], conflicts: [], gaps: [], unsupported: [], span: null },
      '/investigations/c1/evidence': [{ id: 'ev1', title: 'Gate log' }], 'POST /investigations/c1/chronology': CHRON })
    wrap(<ChronologyTab investigationId="c1" editable />)
    const form = await screen.findByRole('form', { name: 'Add a chronology entry' })
    fireEvent.change(within(form).getByLabelText('What happened'), { target: { value: 'Van seen' } })
    fireEvent.change(within(form).getByLabelText('When (UTC)'), { target: { value: '2026-03-01T22:00' } })
    fireEvent.change(within(form).getByLabelText(/Who or what/), { target: { value: 'Red van, K. Mensah,' } })
    await within(form).findByRole('option', { name: 'Gate log' })
    fireEvent.change(within(form).getByLabelText('Rests on evidence'), { target: { value: 'ev1' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add entry' }))
    await screen.findByRole('list', { name: 'Chronology entries' })
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ title: 'Van seen', starts_at: '2026-03-01T22:00:00Z', ends_at: null,
      actors: ['Red van', 'K. Mensah'], evidence_id: 'ev1', certainty: 'reported' })
  })
})

const ROW = (over: object) => ({ id: 'r1', code: 'PIR-1', question: 'Who is probing?', priority: 1, ltiov: null, active: 1, reported: 1, overdue: 1, uncovered: false,
  cells: { human: { active: 1, reported: 0 }, signals: { active: 0, reported: 0 }, imagery: { active: 0, reported: 1 }, open_source: { active: 0, reported: 0 },
    sensor: { active: 0, reported: 0 }, records: { active: 0, reported: 0 }, partner: { active: 0, reported: 0 }, other: { active: 0, reported: 0 } }, ...over })
const TASK = { id: 't1', requirement_id: 'r1', requirement_code: 'PIR-1', title: 'Interview the guard', source_type: 'human', status: 'tasked', assigned_user_id: 'me',
  assignee_name: 'Me Analyst', due_date: '2026-01-01', overdue: true, result: '', investigation_id: null, investigation_title: null, investigation_hidden: false, created_at: '', updated_at: '' }

describe('CollectionPage', () => {
  it('shows the matrix, flags uncovered requirements and updates my task', async () => {
    const calls: Call[] = []
    stub(calls, {
      '/collection': { sources: ['human', 'signals', 'imagery', 'open_source', 'sensor', 'records', 'partner', 'other'], used_sources: ['human', 'imagery'],
        rows: [ROW({}), ROW({ id: 'r2', code: 'PIR-2', uncovered: true, active: 0, reported: 0, overdue: 0, cells: ROW({}).cells })], uncovered: 1, overdue: 1, mine: [TASK] },
      '/investigations/workload': { people: [{ user_id: 'me', name: 'Me Analyst' }] },
      'PATCH /collection/t1': { ...TASK, status: 'reported', result: 'Saw the van' },
    })
    wrap(<CollectionPage />)
    const matrix = await screen.findByRole('region', { name: 'Collection matrix' })
    expect(within(matrix).getByText('Nothing being collected')).toBeTruthy()
    expect(within(matrix).getAllByTitle('Human: 1 active, 0 reported').length).toBe(2)
    expect(within(matrix).getAllByTitle('Imagery: 0 active, 1 reported').length).toBe(2)
    expect(within(screen.getByLabelText('Collection summary')).getByText('With nothing being collected').nextSibling?.textContent).toBe('1')
    const mine = screen.getByRole('list', { name: 'My collection tasks' })
    expect(within(mine).getByText(/Overdue since 2026-01-01/)).toBeTruthy()
    fireEvent.click(within(mine).getByRole('button', { name: 'Update Interview the guard' }))
    const form = screen.getByRole('form', { name: 'Update Interview the guard' })
    fireEvent.change(within(form).getByLabelText('Status'), { target: { value: 'reported' } })
    fireEvent.change(within(form).getByLabelText('What came back'), { target: { value: 'Saw the van' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true))
    expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ status: 'reported', result: 'Saw the van' })
  })

  it('adds a task to a chosen requirement', async () => {
    const calls: Call[] = []
    stub(calls, {
      '/collection': { sources: [], used_sources: [], rows: [ROW({})], uncovered: 0, overdue: 0, mine: [] },
      '/investigations/workload': { people: [{ user_id: 'u2', name: 'Olu Investigator' }] },
      '/collection/requirements/r1': [], 'POST /collection': TASK,
    })
    wrap(<CollectionPage />)
    fireEvent.change(await screen.findByLabelText('Requirement'), { target: { value: 'r1' } })
    const form = await screen.findByRole('form', { name: 'Add a collection task' })
    fireEvent.change(within(form).getByLabelText('What to collect'), { target: { value: 'Pull CCTV' } })
    fireEvent.change(within(form).getByLabelText('Source type'), { target: { value: 'imagery' } })
    await within(form).findByRole('option', { name: 'Olu Investigator' })
    fireEvent.change(within(form).getByLabelText('Assigned to'), { target: { value: 'u2' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add to plan' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ requirement_id: 'r1', title: 'Pull CCTV', source_type: 'imagery', assigned_user_id: 'u2', due_date: null })
  })
})
