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

import { BayesLedgerPanel } from './BayesLedgerPanel'
import { ReportingChainsCard } from './ReportingChainsCard'
import { ReportingLinksCard } from './ReportingLinksCard'
import { lrText } from './chainsDisplay'

const ENTRY = (over: object = {}) => ({ id: 'e1', label: 'Gate sighting', evidence_id: 'v1', evidence_title: 'Gate sighting', p_if_true: 90, p_if_false: 15, note: '',
  author_name: 'Me', created_at: '', lr: 6, diagnosticity: 0.78, before: 40, after: 80, direction: 'supports', non_diagnostic: false, ...over })
const LEDGER = (over: object = {}) => ({ judgment_id: 'j1', statement: 'They will return', status: 'open', prior: 40, stated: 40, stated_term: 'unlikely',
  implied: 40, implied_term: 'unlikely', gap: 0, gap_flag: false, entries: [], most_diagnostic: null, non_diagnostic: 0, ...over })

describe('chains display', () => {
  it('words likelihood ratios', () => {
    expect(lrText(6, false)).toBe('6.0× more likely if true')
    expect(lrText(0.4, false)).toBe('2.5× more likely if false')
    expect(lrText(1.05, true)).toBe('about as likely either way')
  })
})

describe('BayesLedgerPanel', () => {
  it('weighs evidence, charts the implied probability and flags the gap', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/judgments/j1/bayes': LEDGER(), '/investigations/c1/evidence': [{ id: 'v1', title: 'Gate sighting' }],
      'POST /investigations/c1/judgments/j1/bayes': LEDGER({ implied: 80, implied_term: 'likely', gap: 40, gap_flag: true, entries: [ENTRY()], most_diagnostic: 'e1' }) })
    render(<MemoryRouter><BayesLedgerPanel investigationId="c1" judgmentId="j1" editable /></MemoryRouter>)
    const form = await screen.findByRole('form', { name: 'Weigh a piece of evidence' })
    expect((within(form).getByRole('button', { name: 'Weigh it' }) as HTMLButtonElement).disabled).toBe(true)
    await within(form).findByRole('option', { name: 'Gate sighting' })
    fireEvent.change(within(form).getByLabelText('Evidence on this case'), { target: { value: 'v1' } })
    const [t, f] = within(form).getAllByRole('slider')
    fireEvent.change(t, { target: { value: '90' } })
    fireEvent.change(f, { target: { value: '15' } })
    expect(within(form).getByText('This evidence is 6.0× more likely if true.')).toBeTruthy()
    fireEvent.click(within(form).getByRole('button', { name: 'Weigh it' }))
    expect(await screen.findByText(/40 points below what the evidence implies/)).toBeTruthy()
    expect(screen.getByRole('img', { name: /from 40% to 80% over 1 item/ })).toBeTruthy()
    expect(screen.getByText('most diagnostic')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ evidence_id: 'v1', label: '', p_if_true: 90, p_if_false: 15, note: '' })
  })

  it('is read-only on a resolved judgment', async () => {
    stub([], { '/investigations/c1/judgments/j1/bayes': LEDGER({ status: 'resolved', entries: [ENTRY()], implied: 80 }) })
    render(<MemoryRouter><BayesLedgerPanel investigationId="c1" judgmentId="j1" editable /></MemoryRouter>)
    expect(await screen.findByText('6.0× more likely if true')).toBeTruthy()
    expect(screen.queryByRole('form', { name: 'Weigh a piece of evidence' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Remove Gate sighting' })).toBeNull()
  })
})

const N = (id: string, title: string, over: object = {}) => ({ id, title, in_case: true, credibility: null, ...over })

describe('ReportingChainsCard', () => {
  it('shows independent origins, shared origins, loops and false confirmation', async () => {
    stub([], { '/investigations/c1/reporting-chains': { apparent: 4, independent: 2, shared_clusters: 1,
      clusters: [{ origin: [N('o', 'Original tip', { in_case: false })], circular: false, items: [N('a', 'Press report', { credibility: '1' }), N('b', 'Partner cable')], shared: true },
        { origin: [N('c', 'Patrol log')], circular: false, items: [N('c', 'Patrol log')], shared: false }],
      cycles: [[N('x', 'Forum post A'), N('y', 'Forum post B')]], false_confirmations: [N('a', 'Press report')], links: [], nodes: [] } })
    render(<MemoryRouter><ReportingChainsCard investigationId="c1" /></MemoryRouter>)
    expect(await screen.findByRole('img', { name: '50% of reports have their own origin' })).toBeTruthy()
    expect(within(screen.getByRole('alert')).getByText('Press report')).toBeTruthy()
    expect(screen.getByText('Forum post A ⇄ Forum post B')).toBeTruthy()
    const shared = screen.getByRole('list', { name: 'Shared origins' })
    expect(within(shared).getByText('2 reports trace to one origin:')).toBeTruthy()
    expect(within(shared).getByText('(not on this case)')).toBeTruthy()
  })
})

describe('ReportingLinksCard', () => {
  it('links a report to its source and reports the change', async () => {
    const calls: Call[] = []
    const changed = vi.fn()
    stub(calls, { '/evidence/a/reporting-links': { sources: [], repeated_by: [] }, '/investigations/c1/evidence': [{ id: 'a', title: 'Press report' }, { id: 'o', title: 'Original tip' }],
      'POST /evidence/a/reporting-links': { sources: [{ id: 'l1', evidence_id: 'a', source_evidence_id: 'o', relation: 'cites', note: '', other: { id: 'o', title: 'Original tip' } }], repeated_by: [] } })
    render(<MemoryRouter><ReportingLinksCard investigationId="c1" evidenceId="a" canWrite onChanged={changed} /></MemoryRouter>)
    const form = await screen.findByRole('form', { name: 'Link to a source report' })
    await within(form).findByRole('option', { name: 'Original tip' })
    expect(within(form).queryByRole('option', { name: 'Press report' })).toBeNull()
    fireEvent.change(within(form).getByLabelText('This report'), { target: { value: 'cites' } })
    fireEvent.change(within(form).getByLabelText('Source report'), { target: { value: 'o' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Link' }))
    expect(await within(await screen.findByRole('list', { name: 'Comes from' })).findByText('Original tip')).toBeTruthy()
    expect(changed).toHaveBeenCalled()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ source_evidence_id: 'o', relation: 'cites', note: '' })
  })
})
