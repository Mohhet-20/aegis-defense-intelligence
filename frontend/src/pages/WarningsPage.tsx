import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/auth'
import { LoadState } from '../components/investigations/InvestigationBits'
import { errorText, fmtTime, useLoad } from '../components/investigations/useLoad'
import { LevelMeter } from '../components/intel/LevelMeter'
import { INDICATOR_STATUSES, levelMeta, trendText } from '../components/intel/warningDisplay'
import { Button, Card, Field, PageHeader, inputClass } from '../components/ui/Primitives'

/** Indicators & warnings: each warning problem with its computed level, most severe first. */
export function WarningsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const canManage = user?.role === 'administrator' || user?.role === 'analyst' || user?.role === 'investigator'
  const list = useLoad(() => api.intel.problems(), [])
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState<string | null>(null)

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const p = await api.intel.createProblem({ title: title.trim(), description: description.trim() })
      navigate(`/warnings/${p.id}`)
    } catch (err) {
      setError(errorText(err, 'Could not create the warning problem.'))
    }
  }

  return (
    <div>
      <PageHeader
        title="Indicators & warnings"
        description="Each warning problem is watched through weighted indicators. Its level is the weighted share of indicators seen, so a change is always explained by an indicator."
      />
      <LoadState loading={list.loading && !list.data} error={list.error}>
        {list.data && list.data.length === 0 && (
          <Card className="mb-4"><p className="text-sm text-slate-300">No warning problems yet. Start one for a threat you want early warning of, then list what you would expect to see first.</p></Card>
        )}
        <ul aria-label="Warning problems" className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {(list.data ?? []).map((p) => (
            <li key={p.id} className={`rounded-lg border bg-charcoal-800/60 p-4 ${levelMeta(p.level).border}`}>
              <Link to={`/warnings/${p.id}`} className="text-base font-semibold text-accent-400 hover:underline">{p.title}</Link>
              {p.description && <p className="mt-0.5 line-clamp-2 text-sm text-slate-400">{p.description}</p>}
              <div className="mt-3"><LevelMeter level={p.level} percent={p.percent} /></div>
              <p className={`mt-2 text-xs ${p.trend > 0 ? 'text-status-serious' : p.trend < 0 ? 'text-status-good' : 'text-slate-400'}`}>
                <span aria-hidden="true">{p.trend > 0 ? '▲ ' : p.trend < 0 ? '▼ ' : ''}</span>{trendText(p.trend)}
              </p>
              <ul className="mt-2 flex flex-wrap gap-1.5 text-[11px]" aria-label={`Indicators of ${p.title}`}>
                {INDICATOR_STATUSES.map((s) => (
                  <li key={s.key} className={`rounded border px-1.5 py-0.5 ${p.counts[s.key] ? 'border-charcoal-500 text-slate-200' : 'border-charcoal-700 text-slate-500'}`}>
                    {s.label} {p.counts[s.key] ?? 0}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-slate-400">{p.indicator_count} indicator{p.indicator_count === 1 ? '' : 's'}{p.last_change_at ? ` · last change ${fmtTime(p.last_change_at).slice(0, 16)}` : ''}</p>
            </li>
          ))}
        </ul>
      </LoadState>
      {canManage && (
        <Card className="mt-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-200">New warning problem</h2>
          <form onSubmit={create} aria-label="New warning problem" className="grid gap-2 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
            <Field label="Title"><input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required placeholder="e.g. Coordinated perimeter probing" /></Field>
            <Field label="What it warns of"><input className={inputClass} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} /></Field>
            <Button type="submit" disabled={!title.trim()}>Create</Button>
          </form>
          {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
        </Card>
      )}
    </div>
  )
}
