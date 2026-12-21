import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { useState } from 'react'
import { CommandPalette } from './CommandPalette'
import { paletteEntries, scoreEntry } from './paletteSearch'
import { Modal } from '../ui/Primitives'
import type { QuickFindHit } from '../../types/api'

const quick = vi.fn<(q: string) => Promise<QuickFindHit[]>>()
vi.mock('../../api/client', () => ({ api: { search: { quick: (q: string) => quick(q) } } }))

beforeEach(() => {
  quick.mockReset()
  quick.mockResolvedValue([])
})
afterEach(cleanup)

const hit = (over: Partial<QuickFindHit> = {}): QuickFindHit => ({
  type: 'event',
  type_label: 'Event',
  id: 'e1',
  title: 'Convoy sighting near bridge',
  detail: 'high',
  url: '/events/e1',
  simulated: false,
  ...over,
})

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>
}

function Harness({ role = 'analyst' }: { role?: string }) {
  const [open, setOpen] = useState(true)
  return (
    <MemoryRouter initialEntries={['/']}>
      <CommandPalette role={role} open={open} onClose={() => setOpen(false)} />
      <Routes>
        <Route path="*" element={<Where />} />
      </Routes>
      <span data-testid="open">{String(open)}</span>
    </MemoryRouter>
  )
}

const search = () => screen.getByRole('combobox', { name: 'Search pages and records' })
const options = () => screen.queryAllByRole('option').map((o) => o.textContent)

describe('palette search', () => {
  const entries = paletteEntries('administrator')

  it('lists Overview first and only admin pages for administrators', () => {
    expect(entries[0]).toEqual({ to: '/', label: 'Overview', group: 'Home' })
    const analyst = paletteEntries('analyst').map((e) => e.to)
    expect(entries.map((e) => e.to)).toContain('/admin/access')
    expect(analyst).not.toContain('/admin/access')
  })

  it('ranks a label prefix above a group-only hit and rejects non-matches', () => {
    const sensors = entries.find((e) => e.to === '/sensors')!
    const anomaly = entries.find((e) => e.to === '/sensors/anomalies')!
    expect(scoreEntry(sensors, 'sens')!).toBeGreaterThan(scoreEntry(anomaly, 'sens')!)
    expect(scoreEntry(sensors, 'zzzz')).toBeNull()
  })

  it('needs every word and accepts in-order abbreviations', () => {
    const corr = entries.find((e) => e.to === '/correlation')!
    expect(scoreEntry(corr, 'corr review')).not.toBeNull()
    expect(scoreEntry(corr, 'corr sensors')).toBeNull()
    expect(scoreEntry(corr, 'crrv')).not.toBeNull()
  })

  it('treats regex characters in the query literally', () => {
    expect(() => scoreEntry(entries[0], '(*[')).not.toThrow()
  })
})

describe('CommandPalette', () => {
  it('filters as you type and opens the highlighted page with Enter', () => {
    render(<Harness />)
    expect(document.activeElement).toBe(search())
    fireEvent.change(search(), { target: { value: 'anomal' } })
    expect(options()[0]).toMatch(/^Anomaly Review/)
    fireEvent.keyDown(search(), { key: 'Enter' })
    expect(screen.getByTestId('where').textContent).toBe('/sensors/anomalies')
    expect(screen.getByTestId('open').textContent).toBe('false')
  })

  it('moves the active option with the arrow keys and wraps around', () => {
    render(<Harness />)
    fireEvent.change(search(), { target: { value: 'sensor' } })
    const count = options().length
    expect(count).toBeGreaterThan(1)
    const activeId = () => search().getAttribute('aria-activedescendant')
    const first = activeId()
    fireEvent.keyDown(search(), { key: 'ArrowDown' })
    expect(activeId()).not.toBe(first)
    fireEvent.keyDown(search(), { key: 'ArrowUp' })
    fireEvent.keyDown(search(), { key: 'ArrowUp' })
    expect(screen.getAllByRole('option')[count - 1].getAttribute('aria-selected')).toBe('true')
  })

  it('says so when nothing matches, and closes on Escape', async () => {
    render(<Harness />)
    fireEvent.change(search(), { target: { value: 'qqqqqq' } })
    expect(options()).toEqual([])
    await waitFor(() => expect(screen.getByRole('status').textContent).toMatch(/Nothing matches “qqqqqq”/))
    fireEvent.keyDown(search(), { key: 'Escape' })
    expect(screen.getByTestId('open').textContent).toBe('false')
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})

describe('CommandPalette record search', () => {
  it('drops scattered-letter page matches once records are searched, keeping real page matches', () => {
    render(<Harness />)
    fireEvent.change(search(), { target: { value: 'motio' } })
    expect(options().some((o) => o?.startsWith('Model Evaluation'))).toBe(false)
    fireEvent.change(search(), { target: { value: 'sensor' } })
    expect(options().length).toBeGreaterThan(1)
  })

  it('waits for two characters, then lists records below pages and opens one', async () => {
    quick.mockResolvedValue([hit(), hit({ type: 'scenario', type_label: 'Scenario', id: 's1', title: 'Convoy what-if', detail: null, url: '/scenarios/s1', simulated: true })])
    render(<Harness />)
    fireEvent.change(search(), { target: { value: 'c' } })
    await new Promise((r) => setTimeout(r, 300))
    expect(quick).not.toHaveBeenCalled()
    fireEvent.change(search(), { target: { value: 'convoy' } })
    await waitFor(() => expect(screen.getByRole('group', { name: 'Records' })).toBeTruthy())
    expect(quick).toHaveBeenCalledWith('convoy')
    const records = screen.getAllByRole('option').filter((o) => o.closest('[role="group"]')?.getAttribute('aria-labelledby')?.endsWith('-records'))
    expect(records.map((o) => o.textContent)).toEqual(['Convoy sighting near bridgehighEvent', 'Convoy what-ifSimulatedScenario'])
    expect(screen.getByRole('status').textContent).toMatch(/2 records/)
    fireEvent.keyDown(search(), { key: 'End' })
    expect(records[1].getAttribute('aria-selected')).toBe('true')
    fireEvent.keyDown(search(), { key: 'Enter' })
    expect(screen.getByTestId('where').textContent).toBe('/scenarios/s1')
  })

  it('debounces typing into one request and ignores a stale answer', async () => {
    let resolveFirst: (v: QuickFindHit[]) => void = () => {}
    quick.mockImplementationOnce(() => new Promise((r) => (resolveFirst = r)))
    quick.mockResolvedValueOnce([hit({ title: 'Fresh result', id: 'e2', url: '/events/e2' })])
    render(<Harness />)
    fireEvent.change(search(), { target: { value: 'fr' } })
    fireEvent.change(search(), { target: { value: 'fre' } })
    await waitFor(() => expect(quick).toHaveBeenCalledTimes(1))
    expect(quick).toHaveBeenLastCalledWith('fre')
    fireEvent.change(search(), { target: { value: 'fres' } })
    await waitFor(() => expect(screen.getByText('Fresh result')).toBeTruthy())
    resolveFirst([hit({ title: 'Stale result' })])
    await new Promise((r) => setTimeout(r, 0))
    expect(screen.queryByText('Stale result')).toBeNull()
  })

  it('keeps pages usable when record search fails', async () => {
    quick.mockRejectedValue(new Error('offline'))
    render(<Harness />)
    fireEvent.change(search(), { target: { value: 'sensor' } })
    await waitFor(() => expect(screen.getByRole('status').textContent).toMatch(/Record search is unavailable/))
    expect(options().length).toBeGreaterThan(0)
  })
})

describe('Modal', () => {
  function ModalHarness() {
    const [open, setOpen] = useState(false)
    return (
      <>
        <button onClick={() => setOpen(true)}>Open it</button>
        {open && (
          <Modal title="Confirm action" onClose={() => setOpen(false)}>
            <button>First</button>
            <button>Last</button>
          </Modal>
        )}
      </>
    )
  }

  it('is a labelled dialog that takes focus, traps Tab, closes on Escape and restores focus', () => {
    render(<ModalHarness />)
    const opener = screen.getByRole('button', { name: 'Open it' })
    opener.focus()
    fireEvent.click(opener)
    const dialog = screen.getByRole('dialog', { name: 'Confirm action' })
    expect(dialog.getAttribute('aria-modal')).toBe('true')
    const close = screen.getByRole('button', { name: 'Close' })
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'First' }))
    screen.getByRole('button', { name: 'Last' }).focus()
    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(close)
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Last' }))
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(document.activeElement).toBe(opener)
  })
})
