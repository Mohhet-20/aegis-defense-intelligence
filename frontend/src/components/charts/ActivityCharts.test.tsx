import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { CategoryBars, DailyColumns } from './ActivityCharts'
import { fmtCount, niceMax, priorityRows } from './chartFormat'

afterEach(cleanup)

const spoken = (iso: string, n: number) =>
  `${new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { timeZone: 'UTC', weekday: 'long', month: 'long', day: 'numeric' })}: ${n}`

const days = Array.from({ length: 14 }, (_, i) => ({ date: `2026-12-${String(i + 1).padStart(2, '0')}`, count: i === 4 ? 9 : i === 13 ? 3 : 1 }))

describe('chart formatting', () => {
  it('rounds axis maxima to clean numbers', () => {
    expect([0, 1, 3, 9, 11, 180, 4200].map(niceMax)).toEqual([1, 1, 5, 10, 20, 200, 5000])
  })
  it('prints counts in full below 10,000 and compact above', () => {
    expect(fmtCount(9999)).toBe((9999).toLocaleString())
    expect(fmtCount(12_900)).toMatch(/^12\.9\s?K$/i)
  })
  it('orders priorities by urgency, unknown next and unset last', () => {
    const rows = priorityRows([
      { priority: 'unset', count: 50 },
      { priority: 'low', count: 9 },
      { priority: 'zeta', count: 1 },
      { priority: 'critical', count: 2 },
      { priority: 'urgent', count: 1 },
      { priority: 'high', count: 7 },
    ])
    expect(rows.map((r) => r.label)).toEqual(['Critical', 'Urgent', 'High', 'Low', 'Zeta', 'Not set'])
  })
})

describe('DailyColumns', () => {
  it('summarises the series for assistive tech and keeps every value in a table', () => {
    render(<DailyColumns days={days} label="Events per day" />)
    const chart = screen.getByRole('img')
    expect(chart.getAttribute('aria-label')).toMatch(/Events per day: 24 in total, peak 9 on/)
    const rows = screen.getAllByRole('row', { hidden: true })
    expect(rows).toHaveLength(15)
    expect(rows[5].textContent).toContain('9')
  })

  it('labels only the peak and the last day until a day is read', () => {
    const { container } = render(<DailyColumns days={days} label="Events per day" />)
    const capLabels = () => Array.from(container.querySelectorAll('span.font-medium')).map((s) => s.textContent)
    expect(capLabels()).toEqual(['9', '3'])
    const chart = screen.getByRole('img')
    fireEvent.focus(chart)
    fireEvent.keyDown(chart, { key: 'Home' })
    expect(screen.getByText(spoken('2026-12-01', 1))).toBeTruthy()
    fireEvent.keyDown(chart, { key: 'ArrowRight' })
    fireEvent.keyDown(chart, { key: 'ArrowRight' })
    expect(screen.getByText(spoken('2026-12-03', 1))).toBeTruthy()
    fireEvent.keyDown(chart, { key: 'End' })
    expect(screen.getByText(spoken('2026-12-14', 3))).toBeTruthy()
    expect(capLabels()).toEqual([])
  })
})

describe('CategoryBars', () => {
  it('gives each bar its value and share in its accessible name', () => {
    render(<CategoryBars label="Priority" rows={[{ key: 'high', label: 'High', count: 3 }, { key: 'low', label: 'Low', count: 1 }]} />)
    expect(screen.getByLabelText('High: 3 (75%)')).toBeTruthy()
    expect(screen.getByLabelText('Low: 1 (25%)')).toBeTruthy()
  })
})
