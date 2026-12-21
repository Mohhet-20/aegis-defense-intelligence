import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { ReviewPolicyPanel } from './ReviewPolicyPanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('ReviewPolicyPanel', () => {
  it('turns two-person publishing on and saves it', async () => {
    const puts: unknown[] = []
    vi.stubGlobal('fetch', vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'PUT') puts.push(JSON.parse(String(init.body)))
      const body = init?.method === 'PUT' ? puts[puts.length - 1] : { assessment_publish_requires_second_person: false }
      return Promise.resolve(new Response(JSON.stringify(body)))
    }))
    render(<ReviewPolicyPanel />)
    const box = await screen.findByRole('checkbox', { name: /Require a second person to publish/ })
    const save = screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement
    expect(save.disabled).toBe(true)
    fireEvent.click(box)
    expect(save.disabled).toBe(false)
    fireEvent.click(save)
    expect((await screen.findByRole('status')).textContent).toMatch(/can no longer publish their own/)
    expect(puts).toEqual([{ assessment_publish_requires_second_person: true }])
  })
})
