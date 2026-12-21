import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { TasksCard } from './TasksCard'
import type { InvestigationTask } from '../../types/workspace'

const TASK: InvestigationTask = { id: 't1', investigation_id: 'i1', title: 'Pull gate logs', assignee_user_id: 'u2', due_date: null, done_at: null, done_by_user_id: null, created_by_user_id: 'u1', created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:00:00Z' }

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function stub(calls: string[]) {
  let tasks: InvestigationTask[] = [TASK]
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push(`${method} ${url}${init?.body ? ' ' + String(init.body) : ''}`)
    if (url.endsWith('/mentionable')) return Promise.resolve(new Response(JSON.stringify([{ id: 'u2', username: 'investigator', display_name: 'Demo Investigator' }])))
    if (method === 'POST') {
      const created = { ...TASK, id: 't2', title: JSON.parse(String(init?.body)).title, assignee_user_id: null }
      tasks = [...tasks, created]
      return Promise.resolve(new Response(JSON.stringify(created), { status: 201 }))
    }
    if (method === 'PATCH') {
      tasks = tasks.map((t) => (t.id === 't1' ? { ...t, done_at: '2026-12-02T10:00:00Z' } : t))
      return Promise.resolve(new Response(JSON.stringify(tasks[0])))
    }
    return Promise.resolve(new Response(JSON.stringify(tasks)))
  }))
}

describe('TasksCard', () => {
  it('lists tasks with their assignee, ticks one off and adds another', async () => {
    const calls: string[] = []
    stub(calls)
    render(<TasksCard investigationId="i1" editable />)
    const list = await screen.findByRole('list', { name: 'Tasks' })
    expect(within(list).getByText('Pull gate logs')).toBeTruthy()
    await within(list).findByText('for Demo Investigator')

    fireEvent.click(screen.getByRole('checkbox', { name: 'Done: Pull gate logs' }))
    await screen.findByRole('checkbox', { name: 'Reopen Pull gate logs' })
    expect(calls).toContain('PATCH /investigations/i1/tasks/t1 {"done":true}')

    fireEvent.change(screen.getByLabelText('New task'), { target: { value: 'Call the harbour master' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add task' }))
    await screen.findByText('Call the harbour master')
    expect(calls.some((c) => c.startsWith('POST /investigations/i1/tasks {"title":"Call the harbour master"'))).toBe(true)
    await waitFor(() => expect((screen.getByLabelText('New task') as HTMLInputElement).value).toBe(''))
    expect(screen.getByText('1 open, 1 done')).toBeTruthy()
  })

  it('is read-only for people who cannot manage investigations', async () => {
    stub([])
    render(<TasksCard investigationId="i1" editable={false} />)
    const box = await screen.findByRole('checkbox', { name: 'Done: Pull gate logs' })
    expect((box as HTMLInputElement).disabled).toBe(true)
    expect(screen.queryByLabelText('New task')).toBeNull()
    expect(screen.queryByRole('button', { name: /Delete task/ })).toBeNull()
  })
})
