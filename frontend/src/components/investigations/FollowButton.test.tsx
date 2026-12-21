import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { FollowButton } from './FollowButton'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('FollowButton', () => {
  it('follows and unfollows, announcing who else follows', async () => {
    const calls: string[] = []
    let following = false
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      calls.push(`${method} ${url}`)
      if (method === 'PUT') following = true
      if (method === 'DELETE') following = false
      return Promise.resolve(new Response(JSON.stringify({ following, follower_count: following ? 3 : 2 })))
    }))
    render(<FollowButton investigationId="i1" />)
    const button = await screen.findByRole('button', { name: 'Follow' })
    expect(button.getAttribute('aria-pressed')).toBe('false')
    expect(screen.getByText('2 people follow this case.')).toBeTruthy()

    fireEvent.click(button)
    const pressed = await screen.findByRole('button', { name: 'Following' })
    expect(pressed.getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByText('You get notes and status changes; 2 others follow.')).toBeTruthy()

    fireEvent.click(pressed)
    expect(await screen.findByRole('button', { name: 'Follow' })).toBeTruthy()
    expect(calls.map((c) => c.replace(/^(\w+) .*\/investigations\//, '$1 '))).toEqual(['GET i1/follow', 'PUT i1/follow', 'DELETE i1/follow'])
  })

  it('says so when following fails', async () => {
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) =>
      Promise.resolve(init?.method === 'PUT'
        ? new Response(JSON.stringify({ detail: 'nope' }), { status: 500 })
        : new Response(JSON.stringify({ following: false, follower_count: 0 })))))
    render(<FollowButton investigationId="i1" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Follow' }))
    expect(await screen.findByText('Could not follow. Try again.')).toBeTruthy()
  })
})
