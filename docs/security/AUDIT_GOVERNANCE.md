# Audit governance

## What an audit record contains
`audit_records`: `id` (event id), `created_at` (timestamp, UTC), `actor_user_id`, `organization_id`, `action`, `target_type` + `target_id` (resource), `outcome` (`success` | `failure` | `denied`), `request_id` (correlation id, also returned in the `X-Request-ID` header and in error bodies), `context_metadata` (JSON; before/after values where relevant, e.g. `user.update` stores `before`/`after`/`sessions_revoked`).

## Audit ≠ application log
Audit rows are database records written in the request's transaction; ordinary logs (`aegis.*` loggers) are operational telemetry. Request bodies are never logged. Failed-login audit rows store only a short SHA-256 prefix and the length of the identifier — never the identifier or password.

## Coverage
Authentication (`auth.login`, `auth.password_change`, `auth.sessions_revoked`), account and permission changes (`user.create`, `user.update` with before/after, `user.password_reset`), denied authorization (`authz.denied`), data sources (`source.*`), ingestion (`ingestion.run/retry`, `sensor_ingestion.*`), evidence (`evidence.create/update/register/verify_integrity/supersede/review_status_change`), investigations (create/update/transition/members/links/notes/export), assessments (create/update/link/score/review/supersede), relationships/conflicts, detections/inference/tracking/evaluation, devices & fleet (`device.*`, `fleet.*`, `edge_*`), scenarios (`scenario.*`, `dataset.generate`), copilot/retrieval (`copilot.ask` — **query length and result counts, not the question text**; `retrieval.*`), exports (`event.export`, `geospatial.export`, `investigation.export`, `scenario.export`), media (`media.upload`, `media.upload_rejected`, `media.content_access`, `media.integrity_failure`), geospatial candidate generation, and lifecycle (`lifecycle.request/approve/reject/cancel/delete/archive/cleanup_failed/cleanup_completed`).
**Not audited:** ordinary reads of records (only media downloads, exports, retrieval document opens and copilot questions are), and non-mutating validation calls. `GET /audit` itself is not audited.

## Redaction
`audit_service.record` passes every `context_metadata` through `redact()`: keys named `password`, `new_password`, `current_password`, `password_hash`, `secret`, `api_key`, `authorization`, `access_token`, `refresh_token`, `cookie`, `client_secret`, `private_key` (or ending `_password`, `_secret`, `_api_key`, `_private_key`) are replaced by `[REDACTED]`; strings are truncated at 2 000 characters; nesting is capped. This is a safety net, not a reason to pass sensitive data.

## Append-only — what is and is not protected
| Layer | Protection | Defeated by |
|---|---|---|
| API | No route updates or deletes audit rows (`GET` only; test walks the route table). | — |
| ORM | `before_update` / `before_delete` listeners raise `AuditImmutableError`. | Raw SQL, Core bulk statements, `session.execute(delete(...))`. |
| Database (migration `a14c0de5ec01`) | SQLite / PostgreSQL triggers abort `UPDATE` and `DELETE` on `audit_records`. Verified on SQLite (`test_sqlite_trigger_blocks_raw_sql_modification_after_migration`). **The PostgreSQL trigger SQL was written but not executed in this environment.** | A DBA / table owner can `DROP TRIGGER`, `TRUNCATE`, or drop the table. Databases created with `Base.metadata.create_all()` (tests, `scripts/seed.py`) do not get the triggers. |

| Hash chain (migration `e18aud1tcha1n`, `app/services/audit_chain.py`) | Every row written since the migration is a link in its organization's chain (`__system__` for rows without one): `record_hash` = SHA-256 of the row's canonical content plus `prev_hash`, the previous link's hash. Editing, deleting, inserting, reordering or moving any chained row breaks the chain from that point; `GET /audit/integrity` and `scripts/verify_audit_chain.py` recompute it and name the first broken link. | Rewriting a row **and** recomputing every later hash and the chain head. Detected only by comparing the head with a copy kept outside the database (below). |

**Therefore: a privileged database administrator can still modify or remove audit history, but no longer silently**: a partial edit is detected by the chain itself, and a full rewrite by comparing with an externally kept head. The log is *tamper-evident*, not tamper-proof, and carries no legal certification. Rows written before the chain existed are reported as `unchained_rows` and are not covered.

### Verifying and anchoring the chain
* **On demand:** *Audit Explorer → Verify integrity* (administrators), or `GET /api/v1/audit/integrity`: `intact`, `rows_checked`, `head_seq`/`head_hash`, and `first_failure` (`seq`, `reason`: `missing_row` | `broken_link` | `moved_row` | `content_changed` | `head_mismatch`, `audit_id`).
* **Scheduled:** `python scripts/verify_audit_chain.py --json` verifies every organization's chain; exit status 1 on any break, so it can drive an alert.
* **Anchoring:** save that JSON (or at least each `chain_key`, `head_seq`, `head_hash`) somewhere the database administrator cannot write -- a ticket, an e-mail, write-once storage -- for example daily. `scripts/verify_audit_chain.py --expect saved.json` then fails if any saved link has disappeared or has a different hash, which reveals a history rewritten in full.
* **Concurrency:** the chain head (`audit_chain_heads`) is advanced with `UPDATE … RETURNING` in the writer's own transaction, so concurrent writers of one organization are serialised until commit and can never claim the same link (tested with 8 concurrent writers on SQLite; PostgreSQL relies on the same row lock). A rolled-back transaction rolls back its head advance too, so no gap appears.

### Signed checkpoints

*Audit Explorer → Integrity → Download signed checkpoint* (`POST /api/v1/audit/checkpoint`) signs the
organization's current chain head with Ed25519 and downloads it as JSON. It is refused while the chain
is broken, so a tampered state can't be certified. Keep the file where the database administrator
cannot write. Later, *Verify a checkpoint* (`POST /api/v1/audit/checkpoint/verify`) confirms that
this server signed it **and** that the link it names still has the same hash. Together these catch a
history rewritten in full, which the chain check alone reports as intact.

The signing key is derived from `AUDIT_SIGNING_KEY` (or `SECRET_KEY` when unset). Record the public key
(`GET /api/v1/audit/checkpoint/public-key`) out of band, and check checkpoints offline with
`python scripts/verify_audit_checkpoint.py checkpoint.json --public-key <key>`. Without
`--public-key` the script uses the key embedded in the file, which proves only that the file is
unaltered, not who signed it.

## Write-failure policy
* Mutations write the audit row **in the same transaction** as the change. If the audit insert fails the exception propagates and the change is rolled back ("fail closed"). Verified for user create/update and lifecycle execute.
* Exception: the `authz.denied` recorder is best-effort — failing to record a denial must not change a 403 into a 500; the failure is logged (`aegis.security`).
* Some older services commit their own change before the route writes its audit row. The security-governance work converted user create/update; others retain the old ordering, so in those paths an audit failure after the commit can leave an unaudited change (it would surface as a 500). Remaining ones are listed in `KNOWN_RISKS.md`.

## Access
`audit:read` is administrator-only; results are limited to the caller's organization. Filters: action (exact/prefix), outcome, actor, resource type/id, request id, time range; `page_size` ≤ 200. `GET /audit/actions` lists distinct actions for the UI. There is no audit export endpoint.

## Retention
The application never deletes audit rows. `AUDIT_RETENTION_DAYS` (0 = keep forever) only drives `GET /lifecycle/audit-retention`, a count of rows older than the window that an operator could archive externally under their own procedure.
