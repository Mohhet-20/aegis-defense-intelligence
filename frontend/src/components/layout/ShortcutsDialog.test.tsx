import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { ShortcutsDialog } from './ShortcutsDialog'

afterEach(cleanup)

describe('ShortcutsDialog', () => {
  it('is a labelled dialog listing only modifier shortcuts, closed with Escape', () => {
    const onClose = vi.fn()
    render(<ShortcutsDialog onClose={onClose} />)
    const dialog = screen.getByRole('dialog', { name: 'Keyboard shortcuts' })
    expect(dialog.textContent).toContain('Search pages and records')
    const combos = Array.from(dialog.querySelectorAll('dt')).map((dt) => Array.from(dt.querySelectorAll('kbd')).map((k) => k.textContent))
    // Every letter, digit or punctuation key is pressed with a modifier (WCAG 2.1.4); arrows,
    // Home/End, Enter, Esc and Tab are not character keys.
    for (const keys of combos) {
      const printable = keys.filter((k) => k && /^[\x21-\x7e]$/.test(k))
      for (const k of printable) expect(keys.indexOf('Ctrl'), `${k} needs Ctrl`).toBe(keys.indexOf(k) - 1)
    }
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })
})
