import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { WaitingForYou } from './WaitingForYou'

const EMPTY = { assigned: [], assigned_total: 0, to_review: [], to_review_total: 0, questions: [], questions_total: 0, following: [], following_total: 0 }
const stub = (body: unknown, status = 200) =>
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify(body), { status }))))
const renderIt = () => render(<MemoryRouter><WaitingForYou /></MemoryRouter>)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('WaitingForYou', () => {
  it('summarises the queue and links to My Work', async () => {
    stub({ ...EMPTY, questions_total: 1, assigned_total: 3 })
    renderIt()
    const region = await screen.findByRole('region', { name: 'Waiting for you' })
    expect(region.textContent).toContain('1 question for you, 3 investigations assigned to you.')
    expect(screen.getByRole('link', { name: 'Open My Work' }).getAttribute('href')).toBe('/my-work')
  })

  it('shows nothing when nothing is waiting or the request fails', async () => {
    stub(EMPTY)
    const { container } = renderIt()
    await new Promise((r) => setTimeout(r, 20))
    expect(container.textContent).toBe('')
    cleanup()
    stub({ detail: 'no' }, 403)
    const second = renderIt()
    await new Promise((r) => setTimeout(r, 20))
    expect(second.container.textContent).toBe('')
  })
})
