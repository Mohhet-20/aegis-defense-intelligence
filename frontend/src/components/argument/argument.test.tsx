import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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

import { ArgumentMapCard } from './ArgumentMapCard'
import { PatternOfLifeCard } from './PatternOfLifeCard'

const NODE = (id: string, parent: string | null, kind: string, text: string, over: object = {}) => ({ id, parent_id: parent, kind, text, strength: 2, evidence_id: null,
  evidence_title: null, evidence_grade: null, standing: true, author_name: 'Me', created_at: '', ...over })
const MAP = {
  nodes: [NODE('c', null, 'claim', 'An insider opened the gate'), NODE('r', 'c', 'reason', 'Badge used at 02:10'),
    NODE('o', 'c', 'objection', 'Badges are shared'), NODE('e', 'r', 'evidence', '', { evidence_id: 'v', evidence_title: 'Badge log', evidence_grade: 'B2' })],
  claims: [{ id: 'c', verdict: 'contested', standing_reasons: 1, standing_objections: 1, unanswered_objections: ['o'], ungrounded_reasons: [] }],
}

describe('ArgumentMapCard', () => {
  it('shows the tree with a verdict and flags, and adds a rebuttal', async () => {
    const calls: Call[] = []
    const answered = { nodes: [...MAP.nodes.map((n) => (n.id === 'o' ? { ...n, standing: false } : n)), NODE('b', 'o', 'rebuttal', 'Only two badges were active')],
      claims: [{ ...MAP.claims[0], verdict: 'supported', standing_objections: 0, unanswered_objections: [] }] }
    stub(calls, { '/investigations/c1/argument-map': MAP, '/investigations/c1/evidence': [], 'POST /investigations/c1/argument-map': answered })
    render(<MemoryRouter><ArgumentMapCard investigationId="c1" editable /></MemoryRouter>)
    expect(await screen.findByText('Contested')).toBeTruthy()
    expect(screen.getByText('unanswered')).toBeTruthy()
    expect(screen.getByText('B2')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Add rebuttal to: Badges are shared' }))
    const form = screen.getByRole('form', { name: 'Add rebuttal to: Badges are shared' })
    fireEvent.change(within(form).getByLabelText('Rebuttal text'), { target: { value: ' Only two badges were active ' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add' }))
    expect(await screen.findByText('Supported')).toBeTruthy()
    expect(screen.getByText('answered')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ kind: 'rebuttal', parent_id: 'o', text: 'Only two badges were active', evidence_id: null, strength: 2 })
  })

  it('offers only the children each kind allows and nothing to a viewer', async () => {
    stub([], { '/investigations/c1/argument-map': MAP })
    const { unmount } = render(<MemoryRouter><ArgumentMapCard investigationId="c1" editable /></MemoryRouter>)
    await screen.findByText('Contested')
    expect(screen.getByRole('button', { name: 'Add evidence to: Badge used at 02:10' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Add evidence to: An insider opened the gate' })).toBeNull()
    unmount()
    render(<MemoryRouter><ArgumentMapCard investigationId="c1" editable={false} /></MemoryRouter>)
    await screen.findByText('Contested')
    expect(screen.queryByRole('button', { name: /^Add / })).toBeNull()
    expect(screen.queryByRole('button', { name: 'New claim' })).toBeNull()
  })
})

const GRID = () => Array.from({ length: 7 }, () => Array(24).fill(0))
const POL = (over: object = {}) => {
  const grid = GRID(); grid[0][22] = 10; grid[2][12] = 1
  return { grid, by_day: [10, 0, 1, 0, 0, 0, 0], by_hour: Array.from({ length: 24 }, (_, h) => (h === 22 ? 10 : h === 12 ? 1 : 0)), total: 11,
    peak: { day: 'Mon', hour: 22, count: 10, busiest_day: 'Mon', busiest_hour: 22 }, quiet: { from_hour: 23, to_hour: 12, hours: 13 },
    off_pattern: [{ id: 'x', title: 'Van at noon', investigation_id: 'c1', investigation_title: 'Gate', day: 'Wed', hour: 12, at: '2026-03-04T12:00:00Z' }],
    days: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], scope: 'case', actor: null, actors: ['Red Van', 'Guard'], ...over }
}

describe('PatternOfLifeCard', () => {
  it('shows the grid, peak, quiet hours and off-pattern entries, and filters by actor', async () => {
    const calls: Call[] = []
    stub(calls, {})
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const url = String(input).replace(/^.*\/api\/v1/, '')
      calls.push({ method: 'GET', url })
      return Promise.resolve(new Response(JSON.stringify(url.includes('actor=') ? POL({ total: 10, off_pattern: [], actor: 'Red Van' }) : POL()), { status: 200 }))
    }))
    render(<MemoryRouter><PatternOfLifeCard investigationId="c1" /></MemoryRouter>)
    expect(await screen.findByRole('img', { name: '11 entries by day and hour; busiest Mon at 22:00' })).toBeTruthy()
    expect(screen.getByText('Mon 22:00')).toBeTruthy()
    expect(screen.getByText(/nothing between 23:00 and 12:00/)).toBeTruthy()
    expect(within(screen.getByRole('list', { name: 'Off-pattern entries' })).getByText(/Van at noon/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Actor'), { target: { value: 'Red Van' } })
    await waitFor(() => expect(screen.queryByRole('list', { name: 'Off-pattern entries' })).toBeNull())
    expect(calls.some((c) => c.url.includes('actor=Red%20Van'))).toBe(true)
  })

  it('loads an actor across cases', async () => {
    const calls: Call[] = []
    stub(calls, {})
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      calls.push({ method: 'GET', url: String(input).replace(/^.*\/api\/v1/, '') })
      return Promise.resolve(new Response(JSON.stringify(POL({ scope: 'actor', actor: 'Red Van', actors: [], cases: 2 })), { status: 200 }))
    }))
    render(<MemoryRouter><PatternOfLifeCard actorName="Red Van" /></MemoryRouter>)
    expect(await screen.findByText('Red Van across 2 cases')).toBeTruthy()
    expect(calls[0].url.startsWith('/actors/pattern-of-life?name=Red%20Van&tz_offset=')).toBe(true)
    expect(screen.queryByLabelText('Actor')).toBeNull()
  })
})
