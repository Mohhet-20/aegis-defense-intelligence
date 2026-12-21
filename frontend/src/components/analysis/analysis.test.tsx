import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { AchMatrix, EvidenceDetail, WordingResult } from '../../types/workspace'
import { AchMatrixCard } from './AchMatrixCard'
import { ChallengesCard } from './ChallengesCard'
import { SourceGradeCard } from './SourceGradeCard'
import { WordingCheckCard } from './WordingCheckCard'
import { barWidth, gradeText } from './achDisplay'
import { segment } from './wordingSpans'

const authState = vi.hoisted(() => ({ user: { id: 'me', role: 'analyst' } as { id: string; role: string } }))
vi.mock('../../context/auth', () => ({ useAuth: () => ({ user: authState.user }) }))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

type Call = { method: string; url: string; body?: unknown }
function stub(calls: Call[], routes: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^.*\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    const hit = routes[`${method} ${url}`] ?? routes[url]
    return Promise.resolve(new Response(JSON.stringify(hit ?? []), { status: 200 }))
  }))
}

const MATRIX: AchMatrix = {
  hypotheses: [
    { id: 'h1', title: 'Insider', description: '', status: 'open', score: { inconsistency: 0, consistency: 2, inconsistent_items: 0, rated: 2 } },
    { id: 'h2', title: 'Outsider', description: '', status: 'open', score: { inconsistency: 5, consistency: 0, inconsistent_items: 2, rated: 2 } },
  ],
  items: [
    { id: 'i1', label: 'Badge used at 02:10', evidence_id: 'e1', evidence_title: 'Badge log', evidence_grade: 'B2', weight: 'high', ratings: { h1: 'CC', h2: 'II' }, diagnostic: true },
    { id: 'i2', label: 'Weather clear', evidence_id: null, evidence_title: null, evidence_grade: null, weight: 'low', ratings: { h1: 'C', h2: 'C' }, diagnostic: false },
  ],
  ranking: ['h1', 'h2'],
  summary: { least_inconsistent: 'h1', non_diagnostic_items: 1, unrated_cells: 0, cells: 4 },
}

describe('AchMatrixCard', () => {
  it('shows ratings, scores, the leader and non-diagnostic rows', () => {
    render(<AchMatrixCard investigationId="c1" matrix={MATRIX} evidence={[]} editable={false} onMatrix={() => {}} />)
    const summary = screen.getByLabelText('Matrix summary')
    expect(within(summary).getByText('Insider')).toBeTruthy()
    expect(screen.getByText('non-diagnostic')).toBeTruthy()
    expect(screen.getByText('B2')).toBeTruthy()
    expect(screen.getByText('leads')).toBeTruthy()
    expect(screen.getByText('#2')).toBeTruthy()
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(screen.getAllByText('(Very inconsistent)', { exact: false }).length).toBe(1)
  })

  it('saves a rating and hands the recomputed matrix back', async () => {
    const calls: Call[] = []
    const next = { ...MATRIX, summary: { ...MATRIX.summary, least_inconsistent: null } }
    stub(calls, { 'PUT /investigations/c1/ach/ratings': next })
    const onMatrix = vi.fn()
    render(<AchMatrixCard investigationId="c1" matrix={MATRIX} evidence={[]} editable onMatrix={onMatrix} />)
    fireEvent.change(screen.getByLabelText('Weather clear against Outsider'), { target: { value: 'I' } })
    await waitFor(() => expect(onMatrix).toHaveBeenCalledWith(next))
    expect(calls[0].body).toEqual({ item_id: 'i2', hypothesis_id: 'h2', rating: 'I' })
    fireEvent.change(screen.getByLabelText('Weather clear against Insider'), { target: { value: '' } })
    await waitFor(() => expect(calls[1].body).toEqual({ item_id: 'i2', hypothesis_id: 'h1', rating: null }))
  })

  it('adds a row from case evidence, using its title when no label is typed', async () => {
    const calls: Call[] = []
    stub(calls, { 'POST /investigations/c1/ach/items': MATRIX })
    const evidence = [{ id: 'e9', title: 'Fence camera' }] as EvidenceDetail[]
    render(<AchMatrixCard investigationId="c1" matrix={{ ...MATRIX, hypotheses: [], items: [] }} evidence={evidence} editable onMatrix={() => {}} />)
    expect(screen.getByText(/ACH needs at least two hypotheses/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Case evidence (optional)'), { target: { value: 'e9' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add row' }))
    await waitFor(() => expect(calls[0]?.body).toEqual({ label: 'Fence camera', weight: 'medium', evidence_id: 'e9' }))
  })
})

describe('ChallengesCard', () => {
  const CH = (over: object) => ({ id: 'x', target_type: 'case', target_id: null, body: 'Could be cloned', status: 'open', raised_by_user_id: 'other',
    response: '', outcome: null, responded_by_user_id: null, responded_at: null, created_at: '2026-01-01T00:00:00Z', ...over })

  it('lets the owner answer someone else’s challenge, and the raiser withdraw their own', async () => {
    authState.user = { id: 'me', role: 'analyst' }
    const calls: Call[] = []
    stub(calls, {
      '/investigations/c1/challenges': [CH({ id: 'c-a' }), CH({ id: 'c-b', raised_by_user_id: 'me', body: 'Mine' }), CH({ id: 'c-c', status: 'answered', outcome: 'accepted', response: 'Fair', responded_by_user_id: 'other' })],
      '/investigations/c1/mentionable': [{ id: 'other', username: 'o', display_name: 'Olu' }],
    })
    render(<ChallengesCard investigationId="c1" ownerId="me" hypotheses={[]} editable />)
    await screen.findByText('Mine')
    expect(screen.getByText('2 awaiting an answer')).toBeTruthy()
    expect(screen.getByText('Accepted: the analysis changes')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Answer' })).toHaveLength(1)
    expect(screen.getAllByRole('button', { name: 'Withdraw' })).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Answer' }))
    fireEvent.change(screen.getByLabelText('Answer'), { target: { value: 'PIN was entered' } })
    fireEvent.click(screen.getByRole('button', { name: 'Record answer' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ response: 'PIN was entered', outcome: 'rebutted' }))
    expect(calls.find((c) => c.method === 'POST')?.url).toBe('/investigations/c1/challenges/c-a/respond')
  })

  it('raises a challenge against a hypothesis', async () => {
    const calls: Call[] = []
    stub(calls, { '/investigations/c1/challenges': [] })
    render(<ChallengesCard investigationId="c1" ownerId={null} hypotheses={MATRIX.hypotheses} editable />)
    await screen.findByText(/No challenges/)
    fireEvent.change(screen.getByLabelText('Challenge'), { target: { value: 'hypothesis:h2' } })
    fireEvent.change(screen.getByLabelText('Why it may be wrong'), { target: { value: 'Fence was cut' } })
    fireEvent.click(screen.getByRole('button', { name: 'Raise challenge' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ target_type: 'hypothesis', target_id: 'h2', body: 'Fence was cut' }))
  })
})

describe('SourceGradeCard', () => {
  it('shows the grade and saves a new one', async () => {
    const calls: Call[] = []
    stub(calls, { 'PUT /evidence/e1/grade': { grade: 'A1' } })
    const onChanged = vi.fn()
    const ev = { id: 'e1', title: 'Badge log', source_reliability: 'B', info_credibility: '2' } as EvidenceDetail
    render(<SourceGradeCard evidence={ev} canWrite onChanged={onChanged} />)
    expect(screen.getByText(/Grade B2: Usually reliable; probably true/)).toBeTruthy()
    const save = screen.getByRole('button', { name: 'Save grade' }) as HTMLButtonElement
    expect(save.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('Source reliability'), { target: { value: 'A' } })
    fireEvent.change(screen.getByLabelText('Information credibility'), { target: { value: '1' } })
    fireEvent.click(save)
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
    expect(calls[0].body).toEqual({ source_reliability: 'A', info_credibility: '1' })
  })
})

describe('WordingCheckCard', () => {
  it('highlights terms and hedges and lists findings', async () => {
    const text = 'It is very likely an insider. It may be a guard.'
    const result: WordingResult = {
      terms: [{ text: 'very likely', start: 6, end: 17, band: { label: 'very likely', min: 80, max: 95 } }],
      hedges: [{ text: 'may', start: 33, end: 36 }],
      findings: [{ kind: 'vague', sentence: 'It may be a guard.', message: '“may” gives no probability.' }],
      summary: { probability_terms: 1, vague_hedges: 1, implied_range: [80, 95], scale: [{ label: 'very likely', min: 80, max: 95 }, { label: 'likely', min: 55, max: 80 }] },
    }
    const calls: Call[] = []
    stub(calls, { 'POST /analysis/estimative-language': result })
    render(<WordingCheckCard initialText="" />)
    fireEvent.change(screen.getByLabelText('Assessment text'), { target: { value: text } })
    fireEvent.change(screen.getByLabelText('Stated confidence'), { target: { value: 'high' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check wording' }))
    expect(await screen.findByText('No probability given.')).toBeTruthy()
    expect(calls[0].body).toEqual({ text, stated_confidence: 'high' })
    expect(screen.getByText(/the wording spans 80–95%/)).toBeTruthy()
    const checked = screen.getByLabelText('Checked text')
    expect(checked.querySelectorAll('mark')).toHaveLength(2)
    expect(within(checked).getByText('80–95%', { exact: false })).toBeTruthy()
  })
})

describe('helpers', () => {
  it('segments text around marks and skips overlaps', () => {
    const r = { terms: [{ text: 'likely', start: 3, end: 9, band: { label: 'likely', min: 55, max: 80 } }], hedges: [{ text: 'x', start: 5, end: 6 }] } as WordingResult
    expect(segment('It likely is', r).map((p) => [p.kind, p.text])).toEqual([['plain', 'It '], ['term', 'likely'], ['plain', ' is']])
  })
  it('formats grades and bars', () => {
    expect(gradeText('B', null)).toBe('B?')
    expect(gradeText(null, null)).toBeNull()
    expect(barWidth(0, 5)).toBe(0)
    expect(barWidth(5, 5)).toBe(100)
    expect(barWidth(0.1, 100)).toBe(4)
  })
})
