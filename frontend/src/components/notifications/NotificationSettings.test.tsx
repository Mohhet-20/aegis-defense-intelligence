import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { NotificationSettings } from './NotificationSettings'

const OPTIONS = [
  { kind: 'investigation_activity', label: 'New notes in investigations you follow', description: 'Someone else adds a note.', muted: false },
  { kind: 'investigation_status', label: 'Investigation status changes', description: 'Closed, archived, reopened.', muted: true },
]

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function open(container: HTMLElement) {
  const details = container.querySelector('details') as HTMLDetailsElement
  details.open = true
  fireEvent(details, new Event('toggle'))
}

describe('NotificationSettings', () => {
  it('loads when opened and saves each change', async () => {
    const bodies: unknown[] = []
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        const muted = JSON.parse(String(init.body)).muted as string[]
        bodies.push(muted)
        return Promise.resolve(new Response(JSON.stringify({ options: OPTIONS.map((o) => ({ ...o, muted: muted.includes(o.kind) })) })))
      }
      return Promise.resolve(new Response(JSON.stringify({ options: OPTIONS })))
    })
    vi.stubGlobal('fetch', fetchMock)
    const { container } = render(<NotificationSettings />)
    expect(fetchMock).not.toHaveBeenCalled()
    open(container)
    const notes = await screen.findByRole('checkbox', { name: /New notes in investigations you follow/ })
    const status = screen.getByRole('checkbox', { name: /Investigation status changes/ }) as HTMLInputElement
    expect((notes as HTMLInputElement).checked).toBe(true)
    expect(status.checked).toBe(false)

    fireEvent.click(notes)
    await screen.findByText('Saved.')
    expect(bodies).toEqual([['investigation_activity', 'investigation_status']])
    expect((screen.getByRole('checkbox', { name: /New notes/ }) as HTMLInputElement).checked).toBe(false)
  })

  it('restores the previous setting when saving fails', async () => {
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) =>
      Promise.resolve(init?.method === 'PUT'
        ? new Response(JSON.stringify({ detail: 'no' }), { status: 500 })
        : new Response(JSON.stringify({ options: OPTIONS })))))
    const { container } = render(<NotificationSettings />)
    open(container)
    fireEvent.click(await screen.findByRole('checkbox', { name: /Investigation status changes/ }))
    await screen.findByText('Could not save. Your previous settings are kept.')
    await waitFor(() => expect((screen.getByRole('checkbox', { name: /Investigation status changes/ }) as HTMLInputElement).checked).toBe(false))
  })
})
