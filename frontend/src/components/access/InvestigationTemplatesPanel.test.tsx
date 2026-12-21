import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { InvestigationTemplatesPanel } from './InvestigationTemplatesPanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const builtIn = { key: 'sensor_fault', name: 'Sensor fault or data gap', description: '', priority: 'normal', tags: ['sensor'], purpose: 'p', tasks: ['a', 'b'], source: 'built_in', id: null }
const own = { key: 'org:t1', name: 'Drone sighting', description: 'Seen near a site.', priority: 'high', tags: ['drone'], purpose: 'Identify it.', tasks: ['Collect reports'], source: 'organization', id: 't1' }

function stub(templates: unknown[]) {
  const calls: { method: string; url: string; body?: unknown }[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    if (method === 'DELETE') return Promise.resolve(new Response(null, { status: 204 }))
    if (method === 'POST' || method === 'PATCH') {
      return Promise.resolve(new Response(JSON.stringify({ ...own, ...(JSON.parse(String(init?.body)) as object) }), { status: method === 'POST' ? 201 : 200 }))
    }
    return Promise.resolve(new Response(JSON.stringify(templates)))
  }))
  return calls
}

describe('InvestigationTemplatesPanel', () => {
  it('lists the organization’s templates apart from the built-in ones', async () => {
    stub([builtIn, own])
    render(<InvestigationTemplatesPanel />)
    const mine = await screen.findByRole('list', { name: 'Your organization’s templates' })
    expect(within(mine).getByText('Drone sighting')).toBeTruthy()
    expect(within(mine).getByText(/high priority · 1 task · drone/)).toBeTruthy()
    expect(within(screen.getByRole('list', { name: 'Built-in templates' })).getByText('Sensor fault or data gap')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Edit Sensor fault or data gap' })).toBeNull()
  })

  it('adds a template from the form, splitting tags and tasks', async () => {
    const calls = stub([builtIn])
    render(<InvestigationTemplatesPanel />)
    expect(await screen.findByText(/None yet/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'New template' }))
    const form = screen.getByRole('form', { name: 'New template' })
    fireEvent.change(within(form).getByLabelText('Name'), { target: { value: ' Drone sighting ' } })
    fireEvent.change(within(form).getByLabelText('Priority'), { target: { value: 'urgent' } })
    fireEvent.change(within(form).getByLabelText(/Tags/), { target: { value: 'drone, airspace,' } })
    fireEvent.change(within(form).getByLabelText(/Tasks/), { target: { value: 'Collect reports\n\n  Check logs ' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add template' }))
    expect((await screen.findByRole('status')).textContent).toContain('Added “Drone sighting”')
    const post = calls.find((c) => c.method === 'POST')
    expect(post?.body).toEqual({ name: 'Drone sighting', description: '', priority: 'urgent', tags: ['drone', 'airspace'], purpose: '', tasks: ['Collect reports', 'Check logs'] })
    expect(screen.queryByRole('form', { name: 'New template' })).toBeNull()
  })

  it('edits and deletes an organization template', async () => {
    const calls = stub([builtIn, own])
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<InvestigationTemplatesPanel />)
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Drone sighting' }))
    const form = screen.getByRole('form', { name: 'Edit template' })
    expect((within(form).getByLabelText(/Tasks/) as HTMLTextAreaElement).value).toBe('Collect reports')
    fireEvent.change(within(form).getByLabelText('Purpose'), { target: { value: 'Find the operator.' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save template' }))
    expect((await screen.findByRole('status')).textContent).toContain('existing ones keep what they copied')
    expect(calls.find((c) => c.method === 'PATCH')).toMatchObject({ url: '/investigations/templates/t1', body: { purpose: 'Find the operator.' } })

    fireEvent.click(screen.getByRole('button', { name: 'Delete Drone sighting' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.url === '/investigations/templates/t1')).toBe(true))
    expect((await screen.findByRole('status')).textContent).toContain('Deleted “Drone sighting”')
  })
})
