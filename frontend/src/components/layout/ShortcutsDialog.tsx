import { Modal } from '../ui/Primitives'

const SHORTCUTS: { keys: string[]; what: string }[] = [
  { keys: ['Ctrl', 'K'], what: 'Search pages and records (Cmd K on a Mac)' },
  { keys: ['Ctrl', '/'], what: 'Show these shortcuts (Cmd / on a Mac)' },
  { keys: ['↑', '↓'], what: 'Move through search results' },
  { keys: ['Home', 'End'], what: 'First or last search result' },
  { keys: ['Enter'], what: 'Open the highlighted result' },
  { keys: ['Esc'], what: 'Close a dialog or the search' },
  { keys: ['Tab'], what: 'From the top of any page, the first stop is "Skip to main content"' },
]

/** Keyboard shortcuts reference (Ctrl+/ or Cmd+/). Only modifier shortcuts are used, so
 *  speech-input users never trigger one by accident (WCAG 2.1.4). */
export function ShortcutsDialog({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="Keyboard shortcuts" onClose={onClose}>
      <dl className="space-y-2 text-sm">
        {SHORTCUTS.map((s) => (
          <div key={s.what} className="flex items-start justify-between gap-6">
            <dt className="flex shrink-0 gap-1">
              {s.keys.map((k) => (
                <kbd key={k} className="rounded-sm border border-charcoal-600 bg-charcoal-900 px-1.5 py-0.5 font-sans text-xs text-slate-200">
                  {k}
                </kbd>
              ))}
            </dt>
            <dd className="text-right text-slate-300">{s.what}</dd>
          </div>
        ))}
      </dl>
    </Modal>
  )
}
