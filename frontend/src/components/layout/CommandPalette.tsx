import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { QuickFindHit } from '../../types/api'
import { paletteEntries, scoreEntry, type PaletteEntry } from './paletteSearch'

const RECORD_MIN_CHARS = 2
const RECORD_DEBOUNCE_MS = 200
const MAX_PAGES_WITH_RECORDS = 6
const SUBSEQUENCE_ONLY = 5 // scoreEntry's lowest per-word tier (paletteSearch.ts); scores sum per word

type Item = { kind: 'page'; key: string; to: string; page: PaletteEntry } | { kind: 'record'; key: string; to: string; hit: QuickFindHit }
type RecordState = { status: 'idle' | 'loading' | 'done' | 'error'; hits: QuickFindHit[] }

export function CommandPalette({ role, open, onClose }: { role: string | undefined; open: boolean; onClose: () => void }) {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const [records, setRecords] = useState<RecordState>({ status: 'idle', hits: [] })
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const returnFocus = useRef<HTMLElement | null>(null)
  const requestSeq = useRef(0)
  const baseId = useId()
  const listId = `${baseId}-list`
  const entries = useMemo(() => paletteEntries(role), [role])
  const trimmed = query.trim()
  const searchRecords = trimmed.length >= RECORD_MIN_CHARS

  const pages = useMemo(() => {
    if (!trimmed) return entries
    const ranked = entries
      .map((e) => ({ e, s: scoreEntry(e, trimmed) }))
      .filter((r): r is { e: PaletteEntry; s: number } => r.s !== null)
      // With records listed too, a page that matched only as a scattered-letter abbreviation
      // is noise above real hits ("motio" is not "MOdel evaluaTIOn").
      .filter((r) => !searchRecords || r.s > SUBSEQUENCE_ONLY * trimmed.split(/\s+/).length)
      .sort((a, b) => b.s - a.s)
      .map((r) => r.e)
    return searchRecords ? ranked.slice(0, MAX_PAGES_WITH_RECORDS) : ranked
  }, [entries, trimmed, searchRecords])

  // Records are fetched after a short pause in typing. Each request gets a
  // sequence number so a slow early response can never overwrite a later one.
  useEffect(() => {
    if (!open || !searchRecords) {
      requestSeq.current += 1
      setRecords({ status: 'idle', hits: [] })
      return
    }
    const seq = ++requestSeq.current
    setRecords((r) => ({ status: 'loading', hits: r.hits }))
    const timer = window.setTimeout(() => {
      api.search
        .quick(trimmed)
        .then((hits) => {
          if (seq === requestSeq.current) setRecords({ status: 'done', hits })
        })
        .catch(() => {
          if (seq === requestSeq.current) setRecords({ status: 'error', hits: [] })
        })
    }, RECORD_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [open, trimmed, searchRecords])

  const items = useMemo<Item[]>(
    () => [
      ...pages.map((page): Item => ({ kind: 'page', key: `page:${page.to}`, to: page.to, page })),
      ...records.hits.map((hit): Item => ({ kind: 'record', key: `record:${hit.type}:${hit.id}`, to: hit.url, hit })),
    ],
    [pages, records.hits],
  )

  useEffect(() => {
    if (!open) return
    returnFocus.current = document.activeElement as HTMLElement | null
    setQuery('')
    setActive(0)
    inputRef.current?.focus()
    return () => returnFocus.current?.focus?.()
  }, [open])

  useEffect(() => setActive(0), [query])

  // Records arrive after the pages: keep the cursor on a row that still exists.
  useEffect(() => {
    setActive((a) => (a < items.length ? a : 0))
  }, [items.length])

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView?.({ block: 'nearest' })
  }, [active])

  if (!open) return null

  const go = (item: Item | undefined) => {
    if (!item) return
    onClose()
    navigate(item.to)
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    const last = items.length - 1
    if (e.key === 'ArrowDown') setActive((a) => (a >= last ? 0 : a + 1))
    else if (e.key === 'ArrowUp') setActive((a) => (a <= 0 ? last : a - 1))
    else if (e.key === 'Home') setActive(0)
    else if (e.key === 'End') setActive(last)
    else if (e.key === 'Enter') go(items[active])
    else if (e.key === 'Escape') onClose()
    else if (e.key === 'Tab') {
      // The palette is modal: keep focus in the search box.
    } else return
    e.preventDefault()
  }

  const optionId = (i: number) => `${baseId}-opt-${i}`

  const renderOption = (item: Item, i: number) => {
    const isActive = i === active
    const secondary = isActive ? 'text-white' : 'text-slate-400'
    return (
      <li
        key={item.key}
        id={optionId(i)}
        data-index={i}
        role="option"
        aria-selected={isActive}
        onMouseMove={() => setActive(i)}
        onClick={() => go(item)}
        className={`mx-2 flex cursor-pointer items-center justify-between gap-3 rounded-md px-3 py-2 text-sm ${
          isActive ? 'bg-accent-600 text-white' : 'text-slate-200'
        }`}
      >
        {item.kind === 'page' ? (
          <>
            <span className="truncate">{item.page.label}</span>
            <span className={`shrink-0 text-xs ${secondary}`}>{item.page.group}</span>
          </>
        ) : (
          <>
            <span className="min-w-0">
              <span className="block truncate">{item.hit.title}</span>
              {item.hit.detail && <span className={`block truncate text-xs ${secondary}`}>{item.hit.detail}</span>}
            </span>
            <span className={`flex shrink-0 items-center gap-2 text-xs ${secondary}`}>
              {item.hit.simulated && (
                <span className={`rounded-sm border px-1 ${isActive ? 'border-white/70' : 'border-amber-400/60 text-amber-300'}`}>Simulated</span>
              )}
              {item.hit.type_label}
            </span>
          </>
        )}
      </li>
    )
  }

  let statusText = ''
  if (searchRecords && records.status === 'loading' && records.hits.length === 0) statusText = 'Searching records…'
  else if (records.status === 'error') statusText = 'Record search is unavailable right now. Pages are still listed.'
  else if (items.length === 0 && records.status !== 'loading') statusText = `Nothing matches “${trimmed}”.`
  else if (searchRecords && records.status === 'done')
    statusText = records.hits.length ? '' : `No records match “${trimmed}”.`
  const announced = searchRecords && records.status === 'done' ? `${pages.length} pages, ${records.hits.length} records` : ''

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 px-4 pt-[12vh]" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Go to page or record"
        className="w-full max-w-xl overflow-hidden rounded-xl border border-charcoal-600 bg-charcoal-800 shadow-2xl shadow-black/50"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-charcoal-700 px-4">
          <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4 shrink-0 text-slate-400" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="9" cy="9" r="6" />
            <path d="m14 14 4 4" strokeLinecap="round" />
          </svg>
          <input
            ref={inputRef}
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={items[active] ? optionId(active) : undefined}
            aria-label="Search pages and records"
            placeholder="Search pages and records…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            className="h-12 w-full bg-transparent text-sm text-slate-100 placeholder:text-slate-500 focus:outline-hidden"
            spellCheck={false}
            autoComplete="off"
          />
          <kbd className="hidden rounded-sm border border-charcoal-600 px-1.5 py-0.5 text-[11px] text-slate-400 sm:block">Esc</kbd>
        </div>
        <ul ref={listRef} id={listId} role="listbox" aria-label="Pages and records" className="max-h-[55vh] overflow-y-auto py-2">
          {pages.length > 0 && (
            <li role="group" aria-labelledby={`${baseId}-pages`}>
              {searchRecords && <GroupHeading id={`${baseId}-pages`}>Pages</GroupHeading>}
              {!searchRecords && <span id={`${baseId}-pages`} className="sr-only">Pages</span>}
              <ul role="presentation">
                {items.slice(0, pages.length).map((item, i) => renderOption(item, i))}
              </ul>
            </li>
          )}
          {records.hits.length > 0 && (
            <li role="group" aria-labelledby={`${baseId}-records`}>
              <GroupHeading id={`${baseId}-records`}>Records</GroupHeading>
              <ul role="presentation">
                {items.slice(pages.length).map((item, j) => renderOption(item, pages.length + j))}
              </ul>
            </li>
          )}
        </ul>
        <p role="status" aria-live="polite" className={statusText ? 'px-5 pb-4 pt-1 text-sm text-slate-400' : 'sr-only'}>
          {statusText || announced}
        </p>
        <div className="flex gap-4 border-t border-charcoal-700 px-4 py-2 text-[11px] text-slate-400" aria-hidden="true">
          <span>↑↓ to move</span>
          <span>↵ to open</span>
          <span>Esc to close</span>
          <span className="ml-auto">Ctrl / for all shortcuts</span>
        </div>
      </div>
    </div>
  )
}

function GroupHeading({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <span id={id} role="presentation" className="block px-5 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
      {children}
    </span>
  )
}
