import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { CasePolicyPanel } from './CasePolicyPanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('CasePolicyPanel', () => {
  it('edits default due days and the close rule, refusing bad numbers', async () => {
    const puts: unknown[] = []
    vi.stubGlobal('fetch', vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        puts.push(JSON.parse(String(init.body)))
        return Promise.resolve(new Response(String(init.body)))
      }
      return Promise.resolve(new Response(JSON.stringify({ due_days: { low: null, normal: 14, high: null, urgent: null }, close_requires_tasks_done: false, close_requires_challenges_answered: false })))
    }))
    render(<CasePolicyPanel />)
    const urgent = await screen.findByLabelText('urgent')
    expect((screen.getByLabelText('normal') as HTMLInputElement).value).toBe('14')
    const save = screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement
    expect(save.disabled).toBe(true)
    fireEvent.change(urgent, { target: { value: '400' } })
    expect(screen.getByText(/whole number of days from 0 to 365/)).toBeTruthy()
    expect(save.disabled).toBe(true)
    fireEvent.change(urgent, { target: { value: '1' } })
    fireEvent.change(screen.getByLabelText('normal'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('checkbox', { name: /Require every task to be done/ }))
    fireEvent.click(save)
    expect((await screen.findByRole('status')).textContent).toContain('existing due dates are unchanged')
    expect(puts).toEqual([{ due_days: { urgent: 1, high: null, normal: null, low: null }, close_requires_tasks_done: true, close_requires_challenges_answered: false }])
  })
})
