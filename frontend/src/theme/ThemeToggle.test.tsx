import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { ThemeToggle } from './ThemeToggle'
import { applyTheme, storedTheme } from './theme'

afterEach(() => {
  cleanup()
  localStorage.clear()
  applyTheme('dark')
})

describe('theme', () => {
  it('defaults to dark and toggles light on the root element, remembering the choice', () => {
    expect(storedTheme()).toBe('dark')
    render(<ThemeToggle />)
    fireEvent.click(screen.getByRole('button', { name: 'Switch to light theme' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(storedTheme()).toBe('light')
    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
    expect(document.documentElement.dataset.theme).toBeUndefined()
    expect(storedTheme()).toBe('dark')
  })

  it('keeps two toggles on one page in step', () => {
    render(
      <>
        <ThemeToggle />
        <ThemeToggle />
      </>,
    )
    fireEvent.click(screen.getAllByRole('button', { name: 'Switch to light theme' })[0])
    expect(screen.getAllByRole('button', { name: 'Switch to dark theme' })).toHaveLength(2)
  })
})
