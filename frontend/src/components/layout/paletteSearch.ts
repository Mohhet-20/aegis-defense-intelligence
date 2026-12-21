import { visibleGroups } from './navigation'

export interface PaletteEntry {
  to: string
  label: string
  group: string
}

/** Every page this role can open, Overview first, in sidebar order. */
export function paletteEntries(role: string | undefined): PaletteEntry[] {
  return [
    { to: '/', label: 'Overview', group: 'Home' },
    ...visibleGroups(role).flatMap((g) => g.items.map((i) => ({ to: i.to, label: i.label, group: g.title }))),
  ]
}

/**
 * Score how well `query` matches an entry; null when it does not match.
 * Every query word must appear in the label or group (as a substring or, for
 * the label, as an in-order subsequence such as "invdet" for "Investigation
 * Details"). Prefix and word-start hits rank above loose subsequences.
 */
export function scoreEntry(entry: PaletteEntry, query: string): number | null {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (words.length === 0) return 0
  const label = entry.label.toLowerCase()
  const hay = `${label} ${entry.group.toLowerCase()} ${entry.to.toLowerCase()}`
  let score = 0
  for (const w of words) {
    if (label.startsWith(w)) score += 100
    else if (new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`).test(label)) score += 60
    else if (label.includes(w)) score += 40
    else if (hay.includes(w)) score += 20
    else if (isSubsequence(w, label)) score += 5
    else return null
  }
  return score - label.length / 100
}

function isSubsequence(needle: string, hay: string): boolean {
  let i = 0
  for (const ch of hay) if (ch === needle[i]) i += 1
  return i === needle.length
}
