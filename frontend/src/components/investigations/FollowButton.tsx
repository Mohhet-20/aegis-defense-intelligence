import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { FollowState } from '../../types/workspace'

/** Follow an investigation: its new notes and status changes reach your notifications. */
export function FollowButton({ investigationId }: { investigationId: string }) {
  const [state, setState] = useState<FollowState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    setState(null)
    api.workspace.followState(investigationId).then(
      (s) => live && setState(s),
      () => live && setError('Could not load follow status.'),
    )
    return () => {
      live = false
    }
  }, [investigationId])

  if (!state) return error ? <p className="text-xs text-slate-400">{error}</p> : null

  const toggle = () => {
    setBusy(true)
    setError(null)
    api.workspace
      .setFollowing(investigationId, !state.following)
      .then(setState, () => setError(state.following ? 'Could not unfollow. Try again.' : 'Could not follow. Try again.'))
      .finally(() => setBusy(false))
  }

  const others = state.follower_count - (state.following ? 1 : 0)
  return (
    <div className="flex flex-col items-start gap-1 sm:items-end">
      <button
        type="button"
        aria-pressed={state.following}
        disabled={busy}
        onClick={toggle}
        title="Followers are told about new notes and status changes"
        className={`rounded-md border px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
          state.following
            ? 'border-accent-500/50 bg-accent-500/15 text-accent-300 hover:bg-accent-500/25'
            : 'border-charcoal-600 bg-charcoal-700 text-slate-200 hover:bg-charcoal-600'
        }`}
      >
        {state.following ? 'Following' : 'Follow'}
      </button>
      <span className="text-xs text-slate-400" aria-live="polite">
        {error ??
          (state.following
            ? `You get notes and status changes${others > 0 ? `; ${others} other${others === 1 ? '' : 's'} follow` : ''}.`
            : others > 0
              ? `${others} ${others === 1 ? 'person follows' : 'people follow'} this case.`
              : 'Get notes and status changes.')}
      </span>
    </div>
  )
}
