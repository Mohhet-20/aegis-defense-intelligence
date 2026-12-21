import type { WordingResult } from '../../types/workspace'

export type Piece = { text: string; kind: 'plain' } | { text: string; kind: 'term'; band: string; range: string } | { text: string; kind: 'hedge' }

/** Splits the checked text into plain runs and marked terms/hedges for highlighting (spans never overlap). */
export function segment(text: string, result: WordingResult): Piece[] {
  const marks = [
    ...result.terms.map((t) => ({ start: t.start, end: t.end, piece: { kind: 'term' as const, band: t.band.label, range: `${t.band.min}–${t.band.max}%` } })),
    ...result.hedges.map((h) => ({ start: h.start, end: h.end, piece: { kind: 'hedge' as const } })),
  ].sort((a, b) => a.start - b.start)
  const out: Piece[] = []
  let at = 0
  for (const m of marks) {
    if (m.start < at || m.end > text.length) continue
    if (m.start > at) out.push({ kind: 'plain', text: text.slice(at, m.start) })
    out.push({ ...m.piece, text: text.slice(m.start, m.end) } as Piece)
    at = m.end
  }
  if (at < text.length) out.push({ kind: 'plain', text: text.slice(at) })
  return out
}

export const FINDING_LABEL: Record<string, string> = {
  vague: 'No probability given',
  stacked: 'Stacked hedges',
  mixed: 'Mixed estimates',
  confidence: 'Confidence mismatch',
}
