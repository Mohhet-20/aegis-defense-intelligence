import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { RelatedCard } from './RelatedCard'
import type { WorkspaceInvestigation } from '../../types/workspace'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const INV = { id: 'a', title: 'A', status: 'open' } as WorkspaceInvestigation
const REL = { id: 'r1', kind: 'duplicate', direction: 'incoming', label: 'Has duplicate', note: 'same alarm', created_at: '', other: { id: 'b', title: 'Case B', status: 'open', priority: 'high' } }

function stub(calls: { method: string; url: string; body?: unknown }[], hidden = 1) {
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    if (url === '/investigations/a/relations' && method === 'GET') return Promise.resolve(new Response(JSON.stringify({ items: [REL], hidden_count: hidden })))
    if (url.startsWith('/investigations?')) {
      return Promise.resolve(new Response(JSON.stringify({ items: [INV, { id: 'b', title: 'Case B' }, { id: 'c', title: 'Case C' }], total: 3, page: 1, page_size: 10 })))
    }
    if (url === '/investigations/a/follow-up') return Promise.resolve(new Response(JSON.stringify({ id: 'new1' }), { status: 201 }))
    return Promise.resolve(new Response(JSON.stringify({ ...REL, id: 'r2' }), { status: 201 }))
  }))
}

const renderCard = (editable = true) => render(
  <MemoryRouter initialEntries={['/investigations/a']}>
    <Routes>
      <Route path="/investigations/a" element={<RelatedCard inv={INV} editable={editable} canWrite={editable} />} />
      <Route path="/investigations/new1" element={<p>new case page</p>} />
    </Routes>
  </MemoryRouter>,
)

describe('RelatedCard', () => {
  it('lists links phrased from this case and counts hidden ones', async () => {
    stub([])
    renderCard(false)
    const list = await screen.findByRole('list', { name: 'Related investigations' })
    expect(list.textContent).toContain('Has duplicate')
    expect(within(list).getByRole('link', { name: 'Case B' }).getAttribute('href')).toBe('/investigations/b')
    expect(screen.getByText('1 more linked case is restricted and not visible to you.')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Open a follow-up case' })).toBeNull()
  })

  it('finds a case, offering only ones not yet linked, and links it', async () => {
    const calls: { method: string; url: string; body?: unknown }[] = []
    stub(calls, 0)
    renderCard()
    await screen.findByRole('list', { name: 'Related investigations' })
    fireEvent.change(screen.getByLabelText('Find a case to link'), { target: { value: 'case' } })
    fireEvent.click(screen.getByRole('button', { name: 'Find cases' }))
    const form = await screen.findByRole('form', { name: 'Link a case' })
    const options = within(form).getAllByRole('option').map((o) => o.textContent)
    expect(options).toContain('Case C')
    expect(options).not.toContain('Case B')
    expect(options).not.toContain('A')
    fireEvent.change(within(form).getByLabelText('This case is'), { target: { value: 'follow_up' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Link case' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ to_investigation_id: 'c', kind: 'follow_up' })
  })

  it('opens a follow-up case and goes to it', async () => {
    const calls: { method: string; url: string; body?: unknown }[] = []
    stub(calls)
    renderCard()
    fireEvent.click(await screen.findByRole('checkbox', { name: 'copy open tasks' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open a follow-up case' }))
    expect(await screen.findByText('new case page')).toBeTruthy()
    expect(calls.find((c) => c.url === '/investigations/a/follow-up')?.body).toEqual({ copy_open_tasks: false })
  })
})
