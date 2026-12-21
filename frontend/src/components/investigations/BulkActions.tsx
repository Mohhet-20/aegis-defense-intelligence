import { useEffect, useId, useState } from 'react'
import { api } from '../../api/client'
import { governanceApi } from '../../api/governance'
import type { User } from '../../types/api'
import { Button, inputClass } from '../ui/Primitives'
import { ACTIONS, describeBulkResult, plural, toPayload, type Action } from './bulkActionHelpers'
import { errorText } from './useLoad'

/** One change for the selected investigations. The server checks each case on its own. */
export function BulkActions({ selected, onClear, onDone }: { selected: string[]; onClear: () => void; onDone: () => void }) {
  const changeId = useId()
  const valueId = useId()
  const [action, setAction] = useState<Action>('priority')
  const [value, setValue] = useState('high')
  const [users, setUsers] = useState<User[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    if (action === 'assignee' && users === null) {
      governanceApi.users().then((u) => setUsers(u.filter((x) => x.is_active)), () => setUsers([]))
    }
  }, [action, users])

  const payload = selected.length ? toPayload(selected, action, value) : null

  async function apply() {
    if (!payload) return
    setBusy(true)
    setMessage(null)
    try {
      const result = await api.workspace.bulkUpdate(payload)
      setMessage({ ok: true, text: describeBulkResult(result) })
      onDone()
    } catch (err) {
      setMessage({ ok: false, text: errorText(err, 'Could not update the investigations.') })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mb-3">
      {selected.length > 0 && (
        <div role="group" aria-label="Bulk actions" className="flex flex-wrap items-end gap-2 rounded-md border border-accent-500/40 bg-accent-500/10 px-3 py-2">
          <span className="self-center text-sm text-slate-200">{plural(selected.length, 'investigation', 'investigations')} selected</span>
          <div className="text-xs text-slate-400">
            <label htmlFor={changeId} className="mb-1 block">Change</label>
            <select
              id={changeId}
              className={inputClass}
              value={action}
              onChange={(e) => {
                const next = e.target.value as Action
                setAction(next)
                setValue(next === 'priority' ? 'high' : '')
              }}
            >
              {ACTIONS.map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}
            </select>
          </div>
          <div className="text-xs text-slate-400">
            <label htmlFor={valueId} className="mb-1 block">New value</label>
            {action === 'priority' && (
              <select id={valueId} className={inputClass} value={value} onChange={(e) => setValue(e.target.value)}>
                {['low', 'normal', 'high', 'urgent'].map((p) => <option key={p}>{p}</option>)}
              </select>
            )}
            {action === 'assignee' && (
              <select id={valueId} className={inputClass} value={value} onChange={(e) => setValue(e.target.value)}>
                <option value="">Nobody (unassign)</option>
                {(users ?? []).map((u) => <option key={u.id} value={u.id}>{u.display_name} ({u.username})</option>)}
              </select>
            )}
            {action === 'due' && (
              <input type="date" id={valueId} className={inputClass} value={value} min="2000-01-01" max="2100-12-31" onChange={(e) => setValue(e.target.value)} />
            )}
            {(action === 'add_tag' || action === 'remove_tag') && (
              <input id={valueId} className={inputClass} value={value} maxLength={50} placeholder="tag" onChange={(e) => setValue(e.target.value)} />
            )}
          </div>
          <Button onClick={apply} disabled={busy || !payload}>{busy ? 'Applying…' : 'Apply'}</Button>
          <Button variant="secondary" onClick={() => { setMessage(null); onClear() }}>Clear selection</Button>
          {action === 'due' && !value && <span className="self-center text-xs text-slate-400">An empty date clears the due date.</span>}
        </div>
      )}
      <p role="status" className={`mt-2 text-sm empty:mt-0 ${message?.ok ? 'text-status-good' : 'text-status-critical'}`}>{message?.text ?? ''}</p>
    </div>
  )
}
