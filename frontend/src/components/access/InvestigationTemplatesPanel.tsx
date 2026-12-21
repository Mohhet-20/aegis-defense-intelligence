import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import type { InvestigationTemplate, InvestigationTemplateInput } from '../../types/workspace'
import { Button, Card, ErrorState, Field, Spinner, inputClass } from '../ui/Primitives'

const PRIORITIES = ['low', 'normal', 'high', 'urgent']

interface Draft { name: string; description: string; priority: string; tags: string; purpose: string; tasks: string }

const EMPTY: Draft = { name: '', description: '', priority: 'normal', tags: '', purpose: '', tasks: '' }

function toDraft(t: InvestigationTemplate): Draft {
  return { name: t.name, description: t.description, priority: t.priority, tags: t.tags.join(', '), purpose: t.purpose, tasks: t.tasks.join('\n') }
}

function toInput(d: Draft): InvestigationTemplateInput {
  return {
    name: d.name.trim(),
    description: d.description.trim(),
    priority: d.priority,
    tags: d.tags.split(',').map((t) => t.trim()).filter(Boolean),
    purpose: d.purpose.trim(),
    tasks: d.tasks.split('\n').map((t) => t.trim()).filter(Boolean),
  }
}

/** Organization templates for new investigations. The server enforces who may change them
 *  (administrators), unique names and the limits; cases already created keep what they copied. */
export function InvestigationTemplatesPanel() {
  const [templates, setTemplates] = useState<InvestigationTemplate[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [editing, setEditing] = useState<{ id: string | null; draft: Draft } | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.workspace.templates().then(setTemplates, (e) => setError((e as Error).message))
  }, [])
  useEffect(load, [load])

  if (!templates) return error ? <ErrorState message={error} /> : <Spinner />
  const own = templates.filter((t) => t.source === 'organization')
  const builtIn = templates.filter((t) => t.source === 'built_in')

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!editing) return
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      const input = toInput(editing.draft)
      const result = editing.id ? await api.workspace.updateTemplate(editing.id, input) : await api.workspace.createTemplate(input)
      setSaved(editing.id ? `Saved “${result.name}”. New investigations use the change; existing ones keep what they copied.` : `Added “${result.name}”.`)
      setEditing(null)
      load()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(t: InvestigationTemplate) {
    if (!t.id || !window.confirm(`Delete the template “${t.name}”? Investigations already created from it are not changed.`)) return
    setError(null)
    setSaved(null)
    try {
      await api.workspace.deleteTemplate(t.id)
      setSaved(`Deleted “${t.name}”.`)
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const set = (patch: Partial<Draft>) => setEditing((cur) => (cur ? { ...cur, draft: { ...cur.draft, ...patch } } : cur))

  return (
    <div className="max-w-3xl space-y-4">
      <Card>
        <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-200">Investigation templates</h2>
          {!editing && <Button onClick={() => { setSaved(null); setEditing({ id: null, draft: EMPTY }) }}>New template</Button>}
        </div>
        <p className="mb-4 text-sm text-slate-400">
          Starting points offered under “Start from” when someone creates an investigation. A template fills in priority, tags and purpose
          where the creator left them blank and adds its tasks as a checklist. Cases copy these values when they are created, so editing or
          deleting a template never changes existing investigations. Every change is recorded in the audit log.
        </p>
        {error && <div className="mb-3"><ErrorState message={error} /></div>}
        {saved && <p role="status" className="mb-3 text-sm text-status-good">{saved}</p>}

        {editing && (
          <form onSubmit={submit} aria-label={editing.id ? 'Edit template' : 'New template'} className="mb-4 space-y-3 rounded-md border border-charcoal-600 p-3">
            <Field label="Name"><input className={inputClass} value={editing.draft.name} onChange={(e) => set({ name: e.target.value })} required maxLength={100} /></Field>
            <Field label="Description"><input className={inputClass} value={editing.draft.description} onChange={(e) => set({ description: e.target.value })} maxLength={500} /></Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Priority">
                <select className={inputClass} value={editing.draft.priority} onChange={(e) => set({ priority: e.target.value })}>
                  {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
                </select>
              </Field>
              <Field label="Tags (comma separated, up to 10)"><input className={inputClass} value={editing.draft.tags} onChange={(e) => set({ tags: e.target.value })} /></Field>
            </div>
            <Field label="Purpose"><textarea className={inputClass} rows={2} value={editing.draft.purpose} onChange={(e) => set({ purpose: e.target.value })} maxLength={2000} /></Field>
            <Field label="Tasks (one per line, up to 20)"><textarea className={inputClass} rows={5} value={editing.draft.tasks} onChange={(e) => set({ tasks: e.target.value })} /></Field>
            <div className="flex gap-2">
              <Button type="submit" disabled={busy || !editing.draft.name.trim()}>{busy ? 'Saving…' : editing.id ? 'Save template' : 'Add template'}</Button>
              <Button type="button" variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
            </div>
          </form>
        )}

        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Your organization’s templates</h3>
        {own.length === 0 ? (
          <p className="text-sm text-slate-400">None yet. Investigations can still start from the built-in templates below.</p>
        ) : (
          <ul aria-label="Your organization’s templates" className="divide-y divide-charcoal-700">
            {own.map((t) => (
              <li key={t.key} className="flex flex-wrap items-start justify-between gap-2 py-2">
                <div className="min-w-0">
                  <div className="text-sm text-slate-100">{t.name}</div>
                  <div className="text-xs text-slate-400">
                    {t.priority} priority · {t.tasks.length} {t.tasks.length === 1 ? 'task' : 'tasks'}{t.tags.length ? ` · ${t.tags.join(', ')}` : ''}
                  </div>
                  {t.description && <div className="mt-0.5 text-xs text-slate-400">{t.description}</div>}
                </div>
                <div className="flex gap-1.5">
                  <Button variant="secondary" aria-label={`Edit ${t.name}`} onClick={() => { setSaved(null); setEditing({ id: t.id, draft: toDraft(t) }) }}>Edit</Button>
                  <Button variant="danger" aria-label={`Delete ${t.name}`} onClick={() => remove(t)}>Delete</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Built-in templates</h3>
        <p className="mb-2 text-xs text-slate-400">Included with the application for every organization; they cannot be edited.</p>
        <ul aria-label="Built-in templates" className="space-y-1 text-sm text-slate-300">
          {builtIn.map((t) => <li key={t.key}>{t.name} <span className="text-xs text-slate-400">· {t.priority} priority · {t.tasks.length} tasks</span></li>)}
        </ul>
      </Card>
    </div>
  )
}
