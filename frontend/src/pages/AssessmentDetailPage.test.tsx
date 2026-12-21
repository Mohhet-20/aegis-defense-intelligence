import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { AssessmentDetailPage } from './AssessmentDetailPage'

vi.mock('../context/auth', () => ({
  useAuth: () => ({ user: { id: 'u1', role: 'analyst' }, loading: false }),
}))
vi.mock('../components/analytics/AssessmentAdvisoryPanel', () => ({ AssessmentAdvisoryPanel: () => null }))

const base = {
  organization_id: 'o1', question: 'Is the north gate used at night?', scope_description: null, scope_start: null, scope_end: null,
  summary: 'Routine maintenance.', assumptions: [], information_gaps: [], confidence_level: 'moderate', confidence_rationale: null,
  version: 3, author_user_id: 'u1', created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:00:00Z',
}
const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>
}

function stub(record: Record<string, unknown>, twoPerson = false) {
  const posted: { path: string; body: unknown }[] = []
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), 'http://x').pathname
    if (init?.method === 'POST') {
      posted.push({ path, body: JSON.parse(String(init.body)) })
      return json({ ...base, id: 'a2', title: record.title, status: 'draft', version: 1, superseded_by_assessment_id: null, supersedes_assessment_id: 'a1' }, 201)
    }
    if (path.endsWith('/organization/review-policy')) return json({ assessment_publish_requires_second_person: twoPerson })
    if (/\/assessments\/a1$/.test(path)) return json(record)
    if (/\/assessments\/a2$/.test(path)) return json({ ...base, id: 'a2', title: 'Revised', status: 'draft', superseded_by_assessment_id: null, supersedes_assessment_id: 'a1' })
    return json([])
  }))
  return posted
}

const renderAt = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/fusion/assessments/:assessmentId" element={<><AssessmentDetailPage /><Where /></>} />
      </Routes>
    </MemoryRouter>,
  )

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('AssessmentDetailPage', () => {
  it('offers only the allowed status moves and supersedes a published assessment with a reason', async () => {
    const posted = stub({ ...base, id: 'a1', title: 'North gate', status: 'published', superseded_by_assessment_id: null, supersedes_assessment_id: null })
    renderAt('/fusion/assessments/a1')
    await screen.findByRole('button', { name: 'Archive' })
    expect(screen.queryByRole('button', { name: 'Back to draft' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Publish' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Supersede with a new draft' }))
    const create = screen.getByRole('button', { name: 'Create the new draft' }) as HTMLButtonElement
    expect(create.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('Why is it being replaced?'), { target: { value: 'Access logs arrived.' } })
    fireEvent.click(create)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/fusion/assessments/a2'))
    expect(posted).toEqual([{ path: '/api/v1/assessments/a1/supersede', body: { reason: 'Access logs arrived.' } }])
    expect((await screen.findByText(/open the version it supersedes/)).getAttribute('href')).toBe('/fusion/assessments/a1')
  })

  it('marks a superseded assessment, links to its replacement and hides editing', async () => {
    stub({ ...base, id: 'a1', title: 'North gate', status: 'published', superseded_by_assessment_id: 'a2', supersedes_assessment_id: null })
    renderAt('/fusion/assessments/a1')
    const note = await screen.findByRole('note')
    expect(note.textContent).toMatch(/Superseded\./)
    expect(screen.getByRole('link', { name: 'Open the replacement' }).getAttribute('href')).toBe('/fusion/assessments/a2')
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Link evidence' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Supersede with a new draft' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Archive' })).toBeTruthy()
  })

  it('compares a superseded assessment with its replacement when opened', async () => {
    stub({ ...base, id: 'a1', title: 'North gate', status: 'published', superseded_by_assessment_id: 'a2', supersedes_assessment_id: null })
    renderAt('/fusion/assessments/a1')
    const summary = await screen.findByText('Compare with the replacement')
    const details = summary.closest('details') as HTMLDetailsElement
    details.open = true
    fireEvent(details, new Event('toggle'))
    const list = await within(details).findByText('Title')
    expect(list.tagName).toBe('DT')
    expect(details.textContent).toMatch(/BeforeNorth gate/)
    expect(details.textContent).toMatch(/AfterRevised/)
  })

  it('does not let the author publish when the organization requires a second person', async () => {
    stub({ ...base, id: 'a1', title: 'North gate', status: 'in_review', superseded_by_assessment_id: null, supersedes_assessment_id: null }, true)
    renderAt('/fusion/assessments/a1')
    expect(await screen.findByText(/requires a second person to publish/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Publish' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Back to draft' })).toBeTruthy()
  })

  it('offers Publish to the author when the policy is off', async () => {
    stub({ ...base, id: 'a1', title: 'North gate', status: 'in_review', superseded_by_assessment_id: null, supersedes_assessment_id: null })
    renderAt('/fusion/assessments/a1')
    expect(await screen.findByRole('button', { name: 'Publish' })).toBeTruthy()
  })

  it('does not offer to supersede a draft', async () => {
    stub({ ...base, id: 'a1', title: 'North gate', status: 'draft', superseded_by_assessment_id: null, supersedes_assessment_id: null })
    renderAt('/fusion/assessments/a1')
    await screen.findByRole('button', { name: 'Send for review' })
    expect(screen.queryByRole('button', { name: 'Supersede with a new draft' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Edit' })).toBeTruthy()
  })
})
