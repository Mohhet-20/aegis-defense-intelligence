/** The filter part of an address query, sorted, without the page number: how views are compared. */
export function filterQuery(search: string, keys: readonly string[]): string {
  const params = new URLSearchParams(search)
  const kept = keys.filter((k) => params.get(k)).map((k) => [k, params.get(k) as string] as [string, string])
  kept.sort(([a], [b]) => a.localeCompare(b))
  return new URLSearchParams(kept).toString()
}
