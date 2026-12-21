import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { NotesPanel } from './NotesTab'

const NOTE = {
  id: 'n1', investigation_id: 'i1', evidence_id: null, parent_note_id: null, note_kind: 'analyst_interpretation',
  body: 'Gate logs disagree. @analyst please check, cc ops@example.org', tags: [], category: null, author_user_id: 'u1',
  assignee_user_id: null, resolution_status: null, version: 1, created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:00:00Z',
}
const PEOPLE = [
  { id: 'u1', username: 'analyst', display_name: 'Demo Analyst' },
  { id: 'u2', username: 'investigator', display_name: 'Demo Investigator' },
]

function stub() {
  const posted: unknown[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), 'http://x').pathname
    const json = (b: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(b), { status }))
    if (init?.method === 'POST') {
      posted.push(JSON.parse(String(init.body)))
      return json({ ...NOTE, id: 'n2' }, 201)
    }
    if (path.endsWith('/mentionable')) return json(PEOPLE)
    if (path.endsWith('/note-kinds')) return json([{ kind: 'analyst_interpretation', description: 'what you think' }])
    return json([NOTE])
  }))
  return posted
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('NotesPanel mentions', () => {
  it('highlights mentions of people who can open the case, not e-mail addresses', async () => {
    stub()
    render(<NotesPanel investigationId="i1" canWrite />)
    const mark = await screen.findByText('@analyst')
    expect(mark.tagName).toBe('MARK')
    expect(screen.queryByText('@example.org')).toBeNull()
  })

  it('suggests people while typing @ and inserts the chosen username', async () => {
    const posted = stub()
    render(<NotesPanel investigationId="i1" canWrite />)
    await screen.findByText('@analyst')
    const box = screen.getByLabelText('Note') as HTMLTextAreaElement
    fireEvent.change(box, { target: { value: 'Can you confirm @inv' } })
    box.setSelectionRange(20, 20)
    fireEvent.keyUp(box)
    const group = await screen.findByRole('group', { name: 'Mention someone' })
    expect(group.textContent).toContain('@investigator')
    expect(group.textContent).not.toContain('@analyst')
    fireEvent.click(screen.getByRole('button', { name: /@investigator/ }))
    expect(box.value).toBe('Can you confirm @investigator ')

    fireEvent.keyDown(box, { key: 'Escape' })
    fireEvent.click(screen.getByRole('button', { name: 'Add note' }))
    await waitFor(() => expect(posted).toHaveLength(1))
    expect((posted[0] as { body: string }).body).toBe('Can you confirm @investigator ')
  })

  it('keeps the same edit box while typing (no remount on every keystroke)', async () => {
    stub()
    render(<NotesPanel investigationId="i1" canWrite />)
    await screen.findByText('@analyst')
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    const box = screen.getByLabelText('Edit note')
    box.focus()
    fireEvent.change(box, { target: { value: 'Gate logs disagree with the camera.' } })
    expect(screen.getByLabelText('Edit note')).toBe(box)
    expect(document.activeElement).toBe(box)
  })
})

describe('NotesPanel pins', () => {
  it('pins a note, then lists pinned notes first with an Unpin action', async () => {
    const calls: string[] = []
    let pinned: string | null = null
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), 'http://x').pathname
      const json = (b: unknown) => Promise.resolve(new Response(JSON.stringify(b)))
      if (init?.method === 'PUT') {
        calls.push(`PUT ${path}`)
        pinned = '2026-12-02T10:00:00Z'
        return json({ ...NOTE, id: 'n2', pinned_at: pinned })
      }
      if (path.endsWith('/mentionable')) return json(PEOPLE)
      if (path.endsWith('/note-kinds')) return json([])
      return json([NOTE, { ...NOTE, id: 'n2', body: 'Second note', created_at: '2026-12-01T11:00:00Z', pinned_at: pinned }])
    }))
    render(<NotesPanel investigationId="i1" canWrite />)
    const pins = await screen.findAllByRole('button', { name: 'Pin to top' })
    expect(pins).toHaveLength(2)
    fireEvent.click(pins[1])
    await waitFor(() => expect(calls).toEqual(['PUT /api/v1/investigations/i1/notes/n2/pin']))
    await screen.findByRole('button', { name: 'Unpin' })
    expect(screen.getByText('Pinned')).toBeTruthy()
    const bodies = screen.getAllByText(/Second note|Gate logs disagree/).map((e) => e.textContent?.slice(0, 6))
    expect(bodies[0]).toBe('Second')
  })
})
