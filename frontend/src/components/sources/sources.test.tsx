import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { SourceAttributionCard } from './SourceAttributionCard'
import { TradecraftReviewCard } from './TradecraftReviewCard'
import { TrackRecordChart } from './TrackRecordChart'
import { flagText } from './sourceDisplay'
import { IntelSourcesPage } from '../../pages/IntelSourcesPage'
import { IntelSourcePage } from '../../pages/IntelSourcePage'
import { ActorsPage } from '../../pages/ActorsPage'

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
const at = (path: string, route: string, el: React.ReactNode) =>
  render(<MemoryRouter initialEntries={[path]}><Routes><Route path={route} element={el} /><Route path="*" element={<p>elsewhere</p>} /></Routes></MemoryRouter>)

const RECORD = (over: object) => ({ graded: 6, judged: 5, corroborated: 1, refuted: 1, corroboration_rate: 20, credibility: { 1: 1, 2: 0, 3: 1, 4: 2, 5: 1, 6: 1 },
  trend: [{ month: '2026-01', graded: 2, corroborated: 1, rate: 50 }, { month: '2026-02', graded: 3, corroborated: 0, rate: 0 }], flag: 'below_stated', min_graded: 5, ...over })
const SRC = (over: object) => ({ id: 's1', codename: 'NIGHTJAR', kind: 'human', description: 'Gate contractor', status: 'active', stated_reliability: 'B', handler_user_id: 'me',
  handler_name: 'Me Analyst', evidence_count: 6, hidden_evidence: 1, record: RECORD({}), created_at: '', updated_at: 'u1', ...over })

describe('source display', () => {
  it('words the flags', () => {
    expect(flagText(RECORD({}) as never, 'B')).toBe('Credited B, but only 20% of its graded reporting was corroborated.')
    expect(flagText(RECORD({ flag: 'above_stated', corroboration_rate: 90 }) as never, 'D')).toContain('consider an upgrade')
    expect(flagText(RECORD({ flag: null }) as never, 'B')).toBeNull()
  })
})

describe('TrackRecordChart', () => {
  it('describes each month in its label', () => {
    render(<TrackRecordChart record={RECORD({}) as never} />)
    expect(screen.getByRole('img').getAttribute('aria-label')).toBe('Corroboration rate by month. 2026-01: 50% of 2; 2026-02: 0% of 3')
  })
})

describe('IntelSourcesPage', () => {
  it('lists sources with their record and registers a new one', async () => {
    const calls: Call[] = []
    stub(calls, { '/intel-sources': [SRC({})], 'POST /intel-sources': { ...SRC({}), id: 's9' } })
    at('/intel-sources', '/intel-sources', <IntelSourcesPage />)
    const card = (await screen.findByRole('link', { name: 'NIGHTJAR' })).closest('li')!
    expect(within(card).getByText('20%')).toBeTruthy()
    expect(within(card).getByText(/only 20% of its graded reporting/)).toBeTruthy()
    expect(screen.getByText(/1 source with a track record that disagrees/)).toBeTruthy()
    const form = screen.getByRole('form', { name: 'Register a source' })
    fireEvent.change(within(form).getByLabelText('Code name'), { target: { value: 'KESTREL' } })
    fireEvent.change(within(form).getByLabelText('Credited reliability'), { target: { value: 'C' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Register' }))
    await screen.findByText('elsewhere')
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ codename: 'KESTREL', kind: 'human', description: '', stated_reliability: 'C' })
  })
})

describe('IntelSourcePage', () => {
  it('shows the record, grades and reporting, and saves a status change', async () => {
    const calls: Call[] = []
    const detail = { ...SRC({}), evidence: [{ id: 'e1', title: 'Gate report', evidence_type: 'note', grade: 'B4', graded_at: '2026-02-01T00:00:00Z', created_at: '' }] }
    stub(calls, { '/intel-sources/s1': detail, 'PATCH /intel-sources/s1': { ...detail, status: 'under_review', updated_at: 'u2' } })
    at('/intel-sources/s1', '/intel-sources/:sourceId', <IntelSourcePage />)
    expect(await screen.findByRole('heading', { name: 'NIGHTJAR' })).toBeTruthy()
    expect(within(screen.getByLabelText('Credibility grades')).getByText('4: Doubtful')).toBeTruthy()
    expect(within(screen.getByLabelText('Attributed evidence')).getByText('B4')).toBeTruthy()
    expect(screen.getByText('1 restricted item not shown.')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Delete source' })).toBeNull()
    const form = screen.getByRole('form', { name: 'Edit NIGHTJAR' })
    fireEvent.change(within(form).getByLabelText('Status'), { target: { value: 'under_review' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getByText('Under review', { selector: 'span' })).toBeTruthy())
    expect(calls.find((c) => c.method === 'PATCH')?.body).toMatchObject({ status: 'under_review', stated_reliability: 'B' })
  })
})

describe('SourceAttributionCard', () => {
  it('shows the current source and changes it', async () => {
    const calls: Call[] = []
    stub(calls, { '/evidence/e1/intel-source': { source: { id: 's1', codename: 'NIGHTJAR', kind: 'human', status: 'active', stated_reliability: 'B' } },
      '/intel-sources': [SRC({}), SRC({ id: 's2', codename: 'KESTREL', kind: 'partner' }), SRC({ id: 's3', codename: 'OLD', status: 'retired' })],
      'PUT /evidence/e1/intel-source': { source: null } })
    render(<MemoryRouter><SourceAttributionCard evidenceId="e1" canWrite /></MemoryRouter>)
    expect((await screen.findByRole('link', { name: 'NIGHTJAR' })).getAttribute('href')).toBe('/intel-sources/s1')
    await screen.findByRole('option', { name: 'KESTREL (Partner)' })
    expect(screen.queryByRole('option', { name: /OLD/ })).toBeNull()
    fireEvent.change(screen.getByLabelText(/Attribute to/), { target: { value: '' } })
    await waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true))
    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ source_id: null })
  })
})

const STANDARDS = ['sources', 'uncertainty'].map((k) => ({ key: k, title: `Std ${k}`, description: '' }))
const OVERVIEW = { standards: STANDARDS, signals: { sources: { ok: true, text: '3 of 3 evidence item(s) graded.' }, uncertainty: { ok: false, text: 'No key judgments with a probability.' } },
  reviews: [], latest_score: null }

describe('TradecraftReviewCard', () => {
  it('shows signals and records a review once every standard is rated', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/tradecraft-review': OVERVIEW,
      'POST /investigations/c1/tradecraft-review': { ...OVERVIEW, latest_score: 75, reviews: [{ id: 'r1', reviewer_name: 'Me', reviewer_user_id: 'me', summary: '', score: 75, self_review: false, created_at: '2026-01-01T00:00:00Z',
        ratings: { sources: { rating: 'meets', comment: '' }, uncertainty: { rating: 'partially', comment: 'No probabilities' } } }] } })
    render(<MemoryRouter><TradecraftReviewCard investigationId="c1" editable /></MemoryRouter>)
    const list = await screen.findByRole('list', { name: 'Analytic standards' })
    expect(within(list).getByText('3 of 3 evidence item(s) graded.')).toBeTruthy()
    expect(within(list).getByText(/Signal missing/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Review this case' }))
    const submit = screen.getByRole('button', { name: 'Record review' }) as HTMLButtonElement
    fireEvent.click(within(screen.getByRole('group', { name: 'Std sources' })).getByLabelText('Meets'))
    expect(submit.disabled).toBe(true)
    fireEvent.click(within(screen.getByRole('group', { name: 'Std uncertainty' })).getByLabelText('Partly'))
    fireEvent.change(screen.getByLabelText('Comment on Std uncertainty'), { target: { value: 'No probabilities' } })
    expect(submit.disabled).toBe(false)
    fireEvent.click(submit)
    expect(await screen.findByText('75%')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ ratings: { sources: { rating: 'meets', comment: '' }, uncertainty: { rating: 'partially', comment: 'No probabilities' } }, summary: '' })
    expect(screen.getByText('No probabilities')).toBeTruthy()
  })
})

describe('ActorsPage', () => {
  it('lists actors and shows a cross-case conflict on the timeline', async () => {
    stub([], {
      '/actors': { total: 2, multi_case: 1, actors: [
        { key: 'red van', name: 'Red Van', entries: 2, cases: [{ id: 'a', title: 'Gate' }, { id: 'b', title: 'Depot' }], first_seen: '', last_seen: '', places: ['North Gate', 'East Depot'], with: ['K. Mensah'] },
        { key: 'k. mensah', name: 'K. Mensah', entries: 1, cases: [{ id: 'a', title: 'Gate' }], first_seen: '', last_seen: '', places: [], with: [] }] },
      '/actors/timeline?name=Red%20Van': { name: 'Red Van', entries: [
        { id: 'e1', investigation_id: 'b', investigation_title: 'Depot', title: 'Van at depot', starts_at: '2026-03-01T21:30:00Z', ends_at: '2026-03-01T22:30:00Z', certainty: 'confirmed', location: 'East Depot', actors: ['Red Van'] },
        { id: 'e2', investigation_id: 'a', investigation_title: 'Gate', title: 'Van at gate', starts_at: '2026-03-01T22:00:00Z', ends_at: null, certainty: 'confirmed', location: 'North Gate', actors: ['Red Van', 'K. Mensah'] }],
        conflicts: [{ a_id: 'e1', b_id: 'e2', actors: ['Red Van'], locations: ['East Depot', 'North Gate'], kind: 'contradiction', message: 'Red Van placed at East Depot and at North Gate at overlapping times.', cross_case: true }] },
    })
    at('/actors', '/actors', <ActorsPage />)
    const list = await screen.findByRole('list', { name: 'Actors' })
    expect(within(list).getByText('2 cases · 2 entries')).toBeTruthy()
    fireEvent.click(within(list).getByText('Red Van'))
    const conflicts = await screen.findByRole('list', { name: 'Conflicts' })
    expect(within(conflicts).getByText(/Across cases: Contradiction/)).toBeTruthy()
    expect(within(conflicts).getByText(/“Van at depot” in Depot vs “Van at gate” in Gate/)).toBeTruthy()
    const tl = screen.getByRole('list', { name: 'Timeline of Red Van' })
    expect(within(tl).getByRole('link', { name: 'Gate' }).getAttribute('href')).toBe('/investigations/a?tab=chronology')
    expect(within(tl).getByText(/with K. Mensah/)).toBeTruthy()
  })
})
