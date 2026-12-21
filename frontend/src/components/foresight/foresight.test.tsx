import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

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

import { PremortemCard } from './PremortemCard'
import { ScenarioMatrixCard } from './ScenarioMatrixCard'
import { futureName, riskBand } from './foresightDisplay'

const CAUSE = (over: object = {}) => ({ id: 'c1', text: 'The tip was planted', category: 'deception', likelihood: 2, impact: 3, risk: 6, mitigation: '', signpost: 'Second tip',
  status: 'open', indicator_id: null, indicator: null, author_name: 'Me', created_at: '', updated_at: 'u1', ...over })
const SUMMARY = (over: object = {}) => ({ grid: [[1, 0, 0], [0, 0, 1], [0, 0, 0]], open: 2, mitigated: 0, dismissed: 0, high: 1, unmitigated_high: 1, watched: 0,
  categories: [{ category: 'deception', count: 1 }], ...over })
const PM = (causes: object[], summary: object = {}) => ({ causes, summary: SUMMARY(summary), categories: ['evidence', 'deception'] })

describe('foresight display', () => {
  it('bands risk and names futures', () => {
    expect([riskBand(9).label, riskBand(6).label, riskBand(4).label, riskBand(2).label]).toEqual(['High', 'High', 'Medium', 'Low'])
    const m = { x: { name: 'Intent', low: 'Opportunistic', high: 'Directed' }, y: { name: 'Capability', low: 'Crude', high: 'Capable' },
      quadrants: { high_high: { title: 'Prepared attack', narrative: '', signposts: [] }, low_low: { title: '', narrative: '', signposts: [] } } } as never
    expect(futureName(m, 'high_high')).toBe('Prepared attack')
    expect(futureName(m, 'low_low')).toBe('Opportunistic / Crude')
  })
})

describe('PremortemCard', () => {
  it('shows the grid, filters by cell, flags unmitigated high risk and adds a cause', async () => {
    const calls: Call[] = []
    const low = CAUSE({ id: 'c2', text: 'Clock skew', category: 'evidence', likelihood: 1, impact: 1, risk: 1, signpost: '' })
    stub(calls, { '/investigations/c1/premortem': PM([CAUSE(), low]),
      'POST /investigations/c1/premortem': PM([CAUSE(), low, CAUSE({ id: 'c3', text: 'Wrong vehicle', risk: 4, likelihood: 2, impact: 2 })]) })
    render(<MemoryRouter><PremortemCard investigationId="c1" editable /></MemoryRouter>)
    expect(await screen.findByText('None yet: a high risk with no mitigation')).toBeTruthy()
    const cell = screen.getByRole('button', { name: 'Likelihood Medium, impact High: 1 open cause' })
    fireEvent.click(cell)
    expect(cell.getAttribute('aria-pressed')).toBe('true')
    expect(within(screen.getByRole('list', { name: 'Causes' })).queryByText('Clock skew')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Show all' }))
    expect(screen.getByText('Clock skew')).toBeTruthy()
    const form = screen.getByRole('form', { name: 'Add a cause' })
    fireEvent.change(within(form).getByLabelText('What went wrong?'), { target: { value: ' Wrong vehicle ' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add cause' }))
    expect(await screen.findByText('Wrong vehicle')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ text: 'Wrong vehicle', category: 'evidence', likelihood: 2, impact: 2, signpost: '', mitigation: '' })
  })

  it('puts a signpost on a warning board', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/premortem': PM([CAUSE()]), '/warnings': [{ id: 'w1', title: 'Perimeter probing' }],
      'POST /investigations/c1/premortem/c1/watch': PM([CAUSE({ indicator_id: 'i1', indicator: { id: 'i1', problem_id: 'w1', status: 'not_observed' } })], { watched: 1 }) })
    render(<MemoryRouter><PremortemCard investigationId="c1" editable /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('button', { name: 'Watch on a warning board' }))
    const form = screen.getByRole('form', { name: 'Watch: Second tip' })
    await within(form).findByRole('option', { name: 'Perimeter probing' })
    fireEvent.change(within(form).getByLabelText('Warning board'), { target: { value: 'w1' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Watch' }))
    expect((await screen.findByRole('link', { name: 'watched on the warning board' })).getAttribute('href')).toBe('/warnings/w1')
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ problem_id: 'w1', weight: 2 })
  })
})

const MATRIX = (over: object = {}) => ({ id: 'm1', investigation_id: 'c1', focal_question: 'What will the probing become?',
  x: { name: 'Intent', low: 'Opportunistic', high: 'Directed' }, y: { name: 'Capability', low: 'Crude', high: 'Capable' },
  quadrants: { high_high: { title: 'Prepared attack', narrative: 'A directed, capable actor.', signposts: ['Repeat visits'] }, low_high: { title: '', narrative: '', signposts: [] },
    low_low: { title: 'Nuisance', narrative: '', signposts: [] }, high_low: { title: '', narrative: '', signposts: [] } },
  trajectory: [{ x: -40, y: 20, note: 'Single visit', at: '2026-01-01T00:00:00Z', by_name: 'Me', quadrant: 'low_high' }],
  current: 'low_high', drift: null, author_name: 'Me', created_at: '', updated_at: '', ...over })

describe('ScenarioMatrixCard', () => {
  it('plots a position and reports a crossing between futures', async () => {
    const calls: Call[] = []
    const moved = MATRIX({ trajectory: [...MATRIX().trajectory, { x: 20, y: 50, note: 'Planned visit', at: '2026-02-01T00:00:00Z', by_name: 'Me', quadrant: 'high_high' }],
      current: 'high_high', drift: { distance: 67, from_quadrant: 'low_high', to_quadrant: 'high_high', crossed: true } })
    stub(calls, { '/investigations/c1/scenarios': [MATRIX()], 'POST /investigations/c1/scenarios/m1/position': moved })
    render(<MemoryRouter><ScenarioMatrixCard investigationId="c1" editable /></MemoryRouter>)
    expect(await screen.findByRole('img', { name: '1 plotted position; now in “Opportunistic / Capable”' })).toBeTruthy()
    const futures = screen.getByRole('list', { name: 'Futures' })
    expect(within(futures).getByText('A directed, capable actor.')).toBeTruthy()
    const form = screen.getByRole('form', { name: 'Plot where things stand' })
    const [x, y] = within(form).getAllByRole('slider')
    fireEvent.change(x, { target: { value: '20' } })
    fireEvent.change(y, { target: { value: '50' } })
    expect((within(form).getByRole('button', { name: 'Plot position' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.change(within(form).getByLabelText('Why here? (required)'), { target: { value: 'Planned visit' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Plot position' }))
    expect(await screen.findByText('Crossed from “Opportunistic / Capable” into “Prepared attack” at the last update.')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ x: 20, y: 50, note: 'Planned visit' })
    expect(screen.getByText('Positions as a table (2)')).toBeTruthy()
  })

  it('creates a matrix from two uncertainties', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/scenarios': [], 'POST /investigations/c1/scenarios': MATRIX({ trajectory: [], current: null }) })
    render(<MemoryRouter><ScenarioMatrixCard investigationId="c1" editable /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('button', { name: 'New matrix' }))
    const form = screen.getByRole('form', { name: 'New alternative futures matrix' })
    fireEvent.change(within(form).getByLabelText('Focal question'), { target: { value: 'What will the probing become?' } })
    const values: Record<string, string> = { 'Horizontal axis: uncertainty': 'Intent', 'Horizontal axis: low end': 'Opportunistic', 'Horizontal axis: high end': 'Directed',
      'Vertical axis: uncertainty': 'Capability', 'Vertical axis: low end': 'Crude', 'Vertical axis: high end': 'Capable' }
    for (const [label, v] of Object.entries(values)) fireEvent.change(within(form).getByLabelText(label), { target: { value: v } })
    fireEvent.click(within(form).getByRole('button', { name: 'Create matrix' }))
    expect(await screen.findByRole('img', { name: 'No positions plotted yet' })).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ focal_question: 'What will the probing become?',
      x: { name: 'Intent', low: 'Opportunistic', high: 'Directed' }, y: { name: 'Capability', low: 'Crude', high: 'Capable' } })
  })
})
