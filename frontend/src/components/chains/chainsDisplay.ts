import type { ReportingRelation } from '../../types/workspace'

export const RELATIONS: { key: ReportingRelation; label: string; verb: string }[] = [
  { key: 'repeats', label: 'Repeats', verb: 'repeats' },
  { key: 'cites', label: 'Cites', verb: 'cites' },
  { key: 'same_origin', label: 'Same origin as', verb: 'shares an origin with' },
]
export const relationVerb = (r: string) => RELATIONS.find((x) => x.key === r)?.verb ?? r

/** Plain-language likelihood ratio: "3.0× more likely if true", "2.5× more likely if false", or "about as likely either way". */
export function lrText(lr: number, nonDiagnostic: boolean): string {
  if (nonDiagnostic) return 'about as likely either way'
  return lr >= 1 ? `${lr.toFixed(1)}× more likely if true` : `${(1 / lr).toFixed(1)}× more likely if false`
}
