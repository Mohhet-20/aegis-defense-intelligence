import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { CalendarPage } from './CalendarPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const ITEMS = [
  { type: 'investigation', id: 'i1', investigation_id: 'i1', title: 'Harbour gate', investigation_title: 'Harbour gate', due_date: '2030-03-10', priority: 'urgent', status: 'open' },
  { type: 'task', id: 't1', investigation_id: 'i1', title: 'Pull gate logs', investigation_title: 'Harbour gate', due_date: '2030-03-10', priority: 'urgent', status: 'open' },
]

describe('CalendarPage', () => {
  it('asks for the whole weeks of the month and places items on their day', async () => {
    const urls: string[] = []
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      urls.push(String(input).replace(/^.*\/api\/v1/, ''))
      return Promise.resolve(new Response(JSON.stringify(ITEMS)))
    }))
    render(<MemoryRouter initialEntries={['/calendar?month=2030-03']}><CalendarPage /></MemoryRouter>)
    const day = await screen.findAllByRole('list', { name: /^Due 2030-03-10/ })
    expect(urls[0]).toBe('/investigations/calendar?start=2030-02-25&end=2030-03-31')
    const links = within(day[0]).getAllByRole('link')
    expect(links.map((l) => l.getAttribute('href'))).toEqual(['/investigations/i1', '/investigations/i1'])
    expect(within(day[0]).getByText('Pull gate logs')).toBeTruthy()

    fireEvent.click(screen.getByRole('checkbox', { name: 'Only my cases and tasks' }))
    await waitFor(() => expect(urls[urls.length - 1]).toBe('/investigations/calendar?start=2030-02-25&end=2030-03-31&mine=true'))
    fireEvent.click(screen.getByRole('button', { name: 'Next month' }))
    await waitFor(() => expect(urls[urls.length - 1]).toBe('/investigations/calendar?start=2030-04-01&end=2030-05-05&mine=true'))
  })
})
