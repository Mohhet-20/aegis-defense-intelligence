// Colour theme: dark (default) or light. The choice lives in localStorage on this device
// only and is applied as <html data-theme="...">; src/index.css swaps the colour
// variables for [data-theme='light'].

export type Theme = 'dark' | 'light'

const STORAGE_KEY = 'aegis-theme'
export const THEME_EVENT = 'aegis:theme-changed'

export function storedTheme(): Theme {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'light' ? 'light' : 'dark'
  } catch {
    return 'dark' // storage blocked (privacy mode): fall back to the default
  }
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement
  if (theme === 'light') root.dataset.theme = 'light'
  else delete root.dataset.theme
}

export function setTheme(theme: Theme): void {
  try {
    localStorage.setItem(STORAGE_KEY, theme)
  } catch {
    // not persisted; still applied for this page
  }
  applyTheme(theme)
  window.dispatchEvent(new Event(THEME_EVENT))
}
