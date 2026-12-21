import { useEffect, useId, useState, type ChangeEvent } from 'react'
import { governanceApi } from '../../api/governance'
import type { AuditCheckpointVerdict, AuditPublicKey } from '../../types/governance'
import { Button, Card, ErrorState } from '../ui/Primitives'

function download(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

/** Signed checkpoints of the audit chain: issue one to keep outside the database, verify one later. */
export function CheckpointPanel() {
  const ids = useId()
  const [key, setKey] = useState<AuditPublicKey | null>(null)
  const [issued, setIssued] = useState<string | null>(null)
  const [pasted, setPasted] = useState('')
  const [verdict, setVerdict] = useState<AuditCheckpointVerdict | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'issue' | 'verify' | null>(null)

  useEffect(() => {
    governanceApi.checkpointPublicKey().then(setKey, () => undefined)
  }, [])

  const issue = async () => {
    setBusy('issue')
    setError(null)
    try {
      const cp = await governanceApi.issueCheckpoint()
      download(`aegis-audit-checkpoint-${cp.head_seq}-${cp.issued_at.slice(0, 10)}.json`, JSON.stringify(cp, null, 2) + '\n')
      setIssued(`Checkpoint for link ${cp.head_seq} downloaded. Store it where the database administrator cannot write.`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  const verify = async (text: string) => {
    setVerdict(null)
    setError(null)
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      setError('That is not valid JSON. Choose the checkpoint file you downloaded, or paste its contents.')
      return
    }
    setBusy('verify')
    try {
      setVerdict(await governanceApi.verifyCheckpoint(parsed))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (file) await verify(await file.text())
  }

  return (
    <Card className="mb-4">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Signed checkpoints</h3>
      <p className="mt-1 text-xs text-slate-400">
        A checkpoint is the chain head signed with this server&apos;s Ed25519 key. Keep it outside the database. Verifying it later
        proves the server issued it and that history up to that link is unchanged, which catches even a history rewritten in full.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button onClick={issue} disabled={busy !== null}>{busy === 'issue' ? 'Signing…' : 'Download signed checkpoint'}</Button>
        <label className="inline-flex cursor-pointer items-center rounded-md border border-charcoal-600 bg-charcoal-700 px-3 py-1.5 text-sm font-medium text-slate-200 focus-within:ring-2 focus-within:ring-accent-500 hover:bg-charcoal-600">
          Verify a checkpoint file…
          <input type="file" accept="application/json,.json" className="sr-only" onChange={onFile} />
        </label>
      </div>
      <div aria-live="polite" className="mt-2 text-xs text-green-300">{issued}</div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-xs text-slate-400">Or paste a checkpoint</summary>
        <label htmlFor={`${ids}-paste`} className="sr-only">Checkpoint JSON</label>
        <textarea
          id={`${ids}-paste`}
          value={pasted}
          onChange={(e) => setPasted(e.target.value)}
          rows={4}
          spellCheck={false}
          className="mt-2 w-full rounded-md border border-charcoal-600 bg-charcoal-900 p-2 font-mono text-xs text-slate-200"
        />
        <div className="mt-2">
          <Button variant="secondary" onClick={() => verify(pasted)} disabled={busy !== null || !pasted.trim()}>
            {busy === 'verify' ? 'Verifying…' : 'Verify pasted checkpoint'}
          </Button>
        </div>
      </details>
      {error && <div className="mt-3"><ErrorState message={error} /></div>}
      {verdict && (
        <div
          role="status"
          className={`mt-3 rounded-md border px-3 py-2 text-sm ${
            verdict.valid ? 'border-status-good/30 bg-status-good/10 text-status-good' : 'border-status-critical/30 bg-status-critical/10 text-status-critical'
          }`}
        >
          <strong>{verdict.valid ? 'Verified. ' : 'Not verified. '}</strong>
          {verdict.detail}
        </div>
      )}
      {key && (
        <p className="mt-3 text-xs text-slate-400">
          Public key <span className="font-mono text-slate-200">{key.key_id}</span>: record{' '}
          <code tabIndex={0} className="break-all font-mono text-slate-200">{key.public_key}</code> outside the system to check checkpoints offline with{' '}
          <code className="font-mono text-slate-200">scripts/verify_audit_checkpoint.py</code>.
        </p>
      )}
    </Card>
  )
}
