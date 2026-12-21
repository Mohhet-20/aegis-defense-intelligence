import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'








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

import { DeceptionCheckCard } from './DeceptionCheckCard'
import { riskLevel } from './productDisplay'
import { ProductsPage } from '../../pages/ProductsPage'
import { ProductPage } from '../../pages/ProductPage'

const GROUPS = [
  { key: 'mom', title: 'Motive, opportunity and means', questions: [{ key: 'motive', text: 'Reason to mislead?' }] },
  { key: 'eve', title: 'Evaluation of evidence', questions: [{ key: 'too_good', text: 'Too convenient?' }] },
]
const CHECK = { id: 'd1', answers: { motive: { answer: 'yes', note: '' }, too_good: { answer: 'unknown', note: 'n' } }, summary: 'Watch it', risk: 75,
  level: 'high', groups: { mom: 100, eve: 50 }, assessed_by_name: 'Me', created_at: '2026-01-01T00:00:00Z' }

describe('deception display', () => {
  it('bands risk like the server', () => {
    expect([riskLevel(0), riskLevel(24), riskLevel(25), riskLevel(49), riskLevel(50)]).toEqual(['low', 'low', 'moderate', 'moderate', 'high'])
  })
})

describe('DeceptionCheckCard', () => {
  it('shows hints and records a check once every question is answered', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/deception-check': { groups: GROUPS, hints: { motive: 'One source only.' }, checks: [] },
      'POST /investigations/c1/deception-check': { groups: GROUPS, hints: {}, checks: [CHECK] } })
    render(<MemoryRouter><DeceptionCheckCard investigationId="c1" editable /></MemoryRouter>)
    expect(await screen.findByText('One source only.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Run the check' }))
    const submit = screen.getByRole('button', { name: 'Record check' }) as HTMLButtonElement
    fireEvent.click(within(screen.getByRole('radiogroup', { name: 'Reason to mislead?' })).getByLabelText('Yes'))
    expect(submit.disabled).toBe(true)
    fireEvent.click(within(screen.getByRole('radiogroup', { name: 'Too convenient?' })).getByLabelText('Unknown'))
    fireEvent.change(screen.getByLabelText('Note on: Too convenient?'), { target: { value: ' n ' } })
    fireEvent.click(submit)
    expect(await screen.findByText('High deception risk')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ answers: { motive: { answer: 'yes', note: '' }, too_good: { answer: 'unknown', note: 'n' } }, summary: '' })
    const bars = screen.getByRole('group', { name: 'Risk by question group' })
    expect(within(bars).getByText('100%')).toBeTruthy()
    expect(within(bars).getByText(/Evaluation of evidence/)).toBeTruthy()
  })

  it('starts a re-assessment from the last answers', async () => {
    stub([], { '/investigations/c1/deception-check': { groups: GROUPS, hints: {}, checks: [CHECK] } })
    render(<MemoryRouter><DeceptionCheckCard investigationId="c1" editable /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('button', { name: 'Re-assess' }))
    expect((within(screen.getByRole('radiogroup', { name: 'Reason to mislead?' })).getByLabelText('Yes') as HTMLInputElement).checked).toBe(true)
    expect((screen.getByRole('button', { name: 'Record check' }) as HTMLButtonElement).disabled).toBe(false)
  })
})

const PRODUCT = (over: object = {}) => ({ id: 'p1', investigation_id: 'c1', investigation_title: 'Gate case', title: 'Perimeter assessment', bluf: 'More probing is likely.',
  body: 'Details.', marking: 'restricted', status: 'coordination', version: 2, author_user_id: 'a1', author_name: 'Author', published_at: null, published_by_name: null,
  judgments: [{ id: 'j1', statement: 'They will probe again', probability: 70, term: 'likely', confidence: 'moderate', status: 'open', outcome: null }],
  coordination: [{ user_id: 'me', name: 'Me', position: null, comment: '', answered_at: null }, { user_id: 'u2', name: 'Dissenter', position: 'non_concur', comment: 'Drills fit too.', answered_at: 'x' }],
  alternative_views: [{ name: 'Dissenter', comment: 'Drills fit too.' }], ready_to_publish: false, earlier_answers: 1, awaiting_me: true, created_at: '', updated_at: '2026-02-01T00:00:00Z', ...over })

describe('ProductsPage', () => {
  it('lists products with what waits for the caller and filters by status', async () => {
    const calls: Call[] = []
    stub(calls, { '/products': [PRODUCT()], '/products?status=published': [], '/investigations?page=1&page_size=50&sort_by=updated_at&sort_dir=desc': { items: [], total: 0 } })
    at('/products', '/products', <ProductsPage />)
    expect(await screen.findByText('1 product is waiting for your coordination.')).toBeTruthy()
    const list = screen.getByRole('list', { name: 'Products' })
    expect(within(list).getByText('Restricted')).toBeTruthy()
    expect(within(list).getByText(/1 alternative view/)).toBeTruthy()
    expect(within(list).getByText(/1 of 2 coordinators answered/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Published' }))
    expect(await screen.findByText('No products with this status.')).toBeTruthy()
    expect(calls.some((c) => c.url === '/products?status=published')).toBe(true)
  })
})

describe('ProductPage', () => {
  it('shows the marked product with dissent and lets a coordinator answer', async () => {
    const calls: Call[] = []
    const answered = PRODUCT({ coordination: [{ user_id: 'me', name: 'Me', position: 'concur', comment: '', answered_at: 'y' }, PRODUCT().coordination[1]], ready_to_publish: true, awaiting_me: false })
    stub(calls, { '/products/p1': PRODUCT(), 'POST /products/p1/respond': answered, '/continuity/workload': { people: [] } })
    at('/products/p1', '/products/:productId', <ProductPage />)
    expect(await screen.findByRole('heading', { name: 'Alternative views' })).toBeTruthy()
    expect(screen.getAllByText('Restricted')).toHaveLength(2)
    expect(screen.getByText('Drills fit too.')).toBeTruthy()
    expect(screen.getByText('70%')).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Publish' }) as HTMLButtonElement).disabled).toBe(true)
    const form = screen.getByRole('form', { name: 'Your coordination' })
    fireEvent.click(within(form).getByLabelText('Do not concur'))
    expect((within(form).getByRole('button', { name: 'Record answer' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(within(form).getByLabelText('Concur'))
    fireEvent.click(within(form).getByRole('button', { name: 'Record answer' }))
    await waitFor(() => expect((screen.getByRole('button', { name: 'Publish' }) as HTMLButtonElement).disabled).toBe(false))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ position: 'concur', comment: '' })
  })

  it('withdraws a published product with a reason', async () => {
    const calls: Call[] = []
    stub(calls, { '/products/p1': PRODUCT({ status: 'published', published_at: '2026-03-01T00:00:00Z', published_by_name: 'Author', awaiting_me: false }),
      'POST /products/p1/withdraw': PRODUCT({ status: 'withdrawn', awaiting_me: false }) })
    at('/products/p1', '/products/:productId', <ProductPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Withdraw' }))
    fireEvent.change(screen.getByLabelText('Why is it withdrawn?'), { target: { value: 'Superseded' } })
    fireEvent.click(within(screen.getByRole('form', { name: 'Withdraw product' })).getByRole('button', { name: 'Withdraw' }))
    expect(await screen.findByText('Withdrawn: do not rely on this product.')).toBeTruthy()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ reason: 'Superseded' })
  })
})
