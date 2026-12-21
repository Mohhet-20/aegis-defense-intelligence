import { useEffect, useState } from 'react'
import { setTheme, storedTheme, THEME_EVENT, type Theme } from './theme'

/** Header button that switches between the dark and light colour themes. */
export function ThemeToggle({ className = '' }: { className?: string }) {
  const [theme, setLocal] = useState<Theme>(storedTheme)

  useEffect(() => {
    const sync = () => setLocal(storedTheme())
    window.addEventListener(THEME_EVENT, sync)
    return () => window.removeEventListener(THEME_EVENT, sync)
  }, [])

  const next: Theme = theme === 'dark' ? 'light' : 'dark'
  return (
    <button
      type="button"
      onClick={() => setTheme(next)}
      aria-label={`Switch to ${next} theme`}
      title={`Switch to ${next} theme`}
      className={`inline-flex h-8 w-8 items-center justify-center rounded-md border border-charcoal-600 text-slate-400 hover:border-slate-500 hover:text-slate-200 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-accent-500 ${className}`}
    >
      {theme === 'dark' ? (
        // Sun: offered while dark
        <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          <circle cx="10" cy="10" r="3.5" />
          <path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.3 4.3l1.4 1.4M14.3 14.3l1.4 1.4M4.3 15.7l1.4-1.4M14.3 5.7l1.4-1.4" />
        </svg>
      ) : (
        // Moon: offered while light
        <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round">
          <path d="M16.5 12.5A7 7 0 0 1 7.5 3.5a7 7 0 1 0 9 9Z" />
        </svg>
      )}
    </button>
  )
}
