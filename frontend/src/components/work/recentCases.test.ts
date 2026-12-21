import { afterEach, describe, expect, it } from 'vitest'
import { clearRecentCases, forgetCase, recentCases, rememberCase } from './recentCases'

afterEach(() => localStorage.clear())

describe('recent cases', () => {
  it('keeps the latest first, without duplicates, at most 8, per user', () => {
    for (let i = 0; i < 10; i++) rememberCase('u1', { id: `c${i}`, title: `Case ${i}` })
    rememberCase('u1', { id: 'c5', title: 'Case 5 renamed' })
    const list = recentCases('u1')
    expect(list.map((c) => c.id)).toEqual(['c5', 'c9', 'c8', 'c7', 'c6', 'c4', 'c3', 'c2'])
    expect(list[0].title).toBe('Case 5 renamed')
    expect(recentCases('u2')).toEqual([])
    expect(recentCases(undefined)).toEqual([])
  })

  it('forgets one case, clears everything on sign-out and survives bad data', () => {
    rememberCase('u1', { id: 'a', title: 'A' })
    rememberCase('u1', { id: 'b', title: 'B' })
    forgetCase('u1', 'a')
    expect(recentCases('u1').map((c) => c.id)).toEqual(['b'])
    localStorage.setItem('unrelated', 'keep')
    clearRecentCases()
    expect(recentCases('u1')).toEqual([])
    expect(localStorage.getItem('unrelated')).toBe('keep')
    localStorage.setItem('aegis.recent-cases.u3', '{not json')
    expect(recentCases('u3')).toEqual([])
  })
})
