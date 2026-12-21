import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import axe from 'axe-core'

vi.mock('../context/auth', () => ({
  useAuth: () => ({ user: null, loading: false, login: vi.fn(), exploreDemo: vi.fn(), logout: () => undefined }),
}))
import { LoginPage } from './LoginPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// jsdom has no layout engine, so colour contrast and target size are checked by
// backend/scripts/e2e_a11y.py in a real browser; this guards structure: labels,
// roles, names, headings and landmarks.
const JSDOM_UNSUPPORTED = { 'color-contrast': { enabled: false }, 'target-size': { enabled: false } }

describe('LoginPage accessibility', () => {
  it.each([true, false])('has no WCAG A/AA violations (demo enabled: %s)', async (enabled) => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({ enabled, reset_hours: 6 }), { status: 200 }))))
    const { container } = render(<MemoryRouter><LoginPage /></MemoryRouter>)
    await screen.findByRole('button', { name: 'Sign in' })
    if (enabled) await screen.findByRole('button', { name: 'Explore the live demo' })
    const result = await axe.run(container, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
      rules: JSDOM_UNSUPPORTED,
    })
    expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
  })
})
