import { useRef, useState, type SyntheticEvent } from 'react'
import type { MentionableUser } from '../../types/workspace'
import { activeMention, insertMention } from './mentions'

const MAX_SUGGESTIONS = 6

/** Suggests people to @mention while typing in a note. Returns props for the textarea and a row of
 *  suggestion buttons to render below its field (Tab reaches them; Escape hides them). */
export function useMentionInput(value: string, setValue: (v: string) => void, people: MentionableUser[]) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const [caret, setCaret] = useState<number | null>(null)
  const [dismissedAt, setDismissedAt] = useState<number | null>(null)

  const active = caret === null ? null : activeMention(value, caret)
  const matches =
    active && active.start !== dismissedAt
      ? people
          .filter((p) => p.username.toLowerCase().startsWith(active.query) || p.display_name.toLowerCase().includes(active.query))
          .slice(0, MAX_SUGGESTIONS)
      : []

  const track = (e: SyntheticEvent<HTMLTextAreaElement>) => setCaret(e.currentTarget.selectionStart)

  function pick(u: MentionableUser) {
    if (!active || caret === null) return
    const next = insertMention(value, active.start, caret, u.username)
    setValue(next.text)
    setCaret(next.caret)
    requestAnimationFrame(() => {
      ref.current?.focus()
      ref.current?.setSelectionRange(next.caret, next.caret)
    })
  }

  const textareaProps = {
    ref,
    onSelect: track,
    onKeyUp: track,
    onClick: track,
    onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === 'Escape' && active) setDismissedAt(active.start)
    },
  }

  const suggestions =
    matches.length > 0 ? (
      <div role="group" aria-label="Mention someone" className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="text-slate-400">Mention:</span>
        {matches.map((u) => (
          <button
            key={u.id}
            type="button"
            onClick={() => pick(u)}
            className="min-h-6 rounded-sm border border-charcoal-600 px-2 text-slate-200 hover:border-accent-500 hover:text-accent-400"
          >
            @{u.username}
            <span className="ml-1 text-slate-400">{u.display_name}</span>
          </button>
        ))}
      </div>
    ) : null

  return { textareaProps, suggestions }
}
