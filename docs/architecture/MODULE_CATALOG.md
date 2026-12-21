# Module Catalog — AEGIS

the 12 logical backend modules, plus 2 more added (data
quality/observability and event correlation — modules 13-14), plus 5 more
added (evidence, evidence relationships, conflict detection,
assessment, fusion orchestration — modules 15-19), plus the remaining 8
documented extension points for later work. "Logical module" means a set
of files with one responsibility (typically `models/X.py` + `schemas/X.py`
+ `services/X_service.py` + `api/routes/X.py`), not a separate process.

## Implemented modules

### 1. Authentication and authorization
- **Responsibility**: login, token issuance/refresh, password hashing,
  the `Permission`/`Role` model, the `require_permission` route
  dependency, login-failure/lockout handling.
- **Owned data**: none directly (operates on `User`).
- **Main APIs**: `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`,
  `GET /api/v1/auth/me`.
- **Dependencies**: User module.
- **Authorization**: `/login` and `/refresh` are unauthenticated by
  nature; `/me` requires a valid token.
- **Status**: IMPLEMENTED — real bcrypt hashing, real JWT issuance/
  verification, real lockout after `MAX_FAILED_LOGIN_ATTEMPTS`; single-use
  refresh tokens with reuse detection and per-device sessions
  (`auth_session_service.py`); TOTP two-factor sign-in (`mfa_service.py`),
  required per role by `security_policy_service.py`; idle sign-out in the
  browser (`SESSION_IDLE_TIMEOUT_MINUTES`); account-security notices to the
  user (`account_notice_service.py`); passkeys and security keys as a
  second factor (`webauthn_service.py`, py_webauthn). See
  `docs/security/AUTHENTICATION_AND_AUTHORIZATION.md`.
- **Future extension**: SSO/OIDC, passwordless sign-in, a policy requiring passkeys.

### 2. User and organization management
- **Responsibility**: user CRUD, role assignment, organization record.
- **Owned data**: `User`, `Organization`.
- **Main APIs**: `GET/POST /api/v1/users`, `GET/PATCH /api/v1/users/{id}`.
- **Dependencies**: Authentication module (for `require_permission`).
- **Authorization**: `USER_MANAGE` permission (administrator only by
  default `ROLE_PERMISSIONS`).
- **Status**: IMPLEMENTED.
- **Future extension**: multi-organization tenant isolation.

### 3. Data-source registry
- **Responsibility**: register/manage the sources events and
  observations come from; track reliability metadata and last
  ingestion attempt/success; enable/disable; explicit reliability-weight
  changes with a required reason; connector config validation and
  connectivity checks.
- **Owned data**: `DataSource` (adds `owner_team`,
  `connection_mode`, `enabled`, `last_error_category`, `config_revision`,
  `last_checkpoint_cursor`/`_at`, `reliability_weight`).
- **Main APIs**: `GET/POST /api/v1/sources`, `GET/PATCH /api/v1/sources/{id}`,
  `POST /api/v1/sources/{id}/enable|disable`,
  `PUT /api/v1/sources/{id}/reliability`,
  `POST /api/v1/sources/{id}/validate-config|check-connectivity|run`.
- **Status**: IMPLEMENTED, extended — real connector
  implementations now exist (`app/connectors/`: `http_api`,
  `synthetic_demo`, plus the file-upload `json`/`csv` connectors); see
  `docs/architecture/CONNECTOR_ARCHITECTURE.md`. Reliability weight is
  still a human-set configuration value, never computed — see
  `docs/analytics/SOURCE_RELIABILITY.md`.
- **Future extension**: computed reliability scoring from fusion history --
  explicitly confirmed STILL not built either (see
  `docs/analytics/CONFIDENCE_AND_SOURCE_RELIABILITY.md`); additional
  connector types (message queues, streaming feeds).

### 4. Event management
- **Responsibility**: canonical event storage, list/detail/filter/
  paginate; provenance and correlation lookups.
- **Owned data**: `Event` (broadens `data_origin` to include
  `"external_source"`, and `provenance` now carries
  `raw_record_id`/`connector_type`/`normalization_version`/etc.).
- **Main APIs**: `GET /api/v1/events`, `GET /api/v1/events/{id}`,
  `GET /api/v1/events/export`, `GET /api/v1/events/{id}/raw-record`,
  `GET /api/v1/events/{id}/correlations`.
  The list and export take a keyword search `q` (`event_service.keyword_conditions`,
  shared with watchlists, module 20); `GET /api/v1/search/quick` serves the
  Ctrl+K palette (`quick_find_service.py`).
- **Status**: IMPLEMENTED, extended — events are still
  created only via the ingestion pipeline (module 5) or seed data, never
  a raw "create event" POST, because every event must carry real
  provenance (Rule 9). Export is permission-gated separately
  (`DATA_EXPORT`) and row-bounded — see `docs/api/INGESTION_API.md`.
- **Future extension**: the fusion layer added evidence/relationship/conflict/
  assessment linkage around events (modules 15-19 below) without changing
  `Event` itself at all — any still-deeper linkage remains out of scope.

### 5. Ingestion job management
- **Responsibility**: JSON/CSV upload validation, normalization,
  duplicate detection, event creation, job-state tracking with
  accepted/rejected/skipped/duplicate counts; connector-driven ("run
  source") batches through the same engine; retry of a connector-driven
  job; raw-record provenance listing.
- **Owned data**: `IngestionJob` (adds `trigger_type`,
  `retry_count`, `correlation_id`), `RawRecord`.
- **Main APIs**: `POST /api/v1/ingestion/jobs`, `GET /api/v1/ingestion/jobs`,
  `GET /api/v1/ingestion/jobs/{id}`,
  `GET /api/v1/ingestion/jobs/{id}/raw-records`,
  `POST /api/v1/ingestion/jobs/{id}/retry`.
- **Status**: IMPLEMENTED, rewritten on a single shared
  `_process_batch()` engine (`app/services/ingestion_service.py`) used by
  both file-upload and connector-driven runs. Real validation
  (`validation_service.py`), real normalization (`normalization_service.py`),
  real duplicate detection with a SAVEPOINT-protected DB race backstop
  (`docs/data/DEDUPLICATION_POLICY.md`), real per-record provenance
  (`docs/data/DATA_PROVENANCE.md`).
- **Future extension**: scheduled/streaming ingestion (a connector that
  fetches on its own schedule rather than only via an explicit `/run`
  call) remains fusion-adjacent future work; this module's pull-based
  foundation is what such a scheduler would call into.

### 6. Asset registry
- **Responsibility**: track entities of interest (people, vehicles,
  facilities, equipment — whatever `entity_type` the analyst needs)
  with optional location/metadata.
- **Owned data**: `Asset`.
- **Main APIs**: `GET/POST /api/v1/assets`, `GET/PATCH /api/v1/assets/{id}`.
- **Status**: IMPLEMENTED.

### 7. Observation and sensor interfaces
- **Responsibility**: sensor registry (identity, type, status,
  last-seen) and the observation record shape sensors report into.
- **Owned data**: `Sensor`, `Observation`.
- **Main APIs**: `GET/POST /api/v1/sensors`, `GET/PATCH /api/v1/sensors/{id}`,
  `GET /api/v1/observations`.
- **Status**: IMPLEMENTED as a *foundation* — registry + storage shape
  are real; there is no sensor-health computation, no cross-source
  association, no quality scoring yet (that's the multi-sensor layer). Observations
  can be created via seed data for demonstration; no live sensor feed
  exists (Rule 9).

### 8. Investigation and case management
- **Responsibility**: case lifecycle, linked events, resolution notes.
- **Owned data**: `Investigation` (adds `purpose`, `scope`,
  `collaborator_user_ids`; `evidence_refs` can now hold real `Evidence.id`
  values from module 15 below, though no dedicated endpoint links them yet).
- **Main APIs**: `GET/POST /api/v1/investigations`,
  `GET/PATCH /api/v1/investigations/{id}`, `GET /api/v1/investigations/my-work`
  (the caller's queue: assigned cases, cases to review, open questions;
  `app/services/my_work_service.py`).
- **Status**: IMPLEMENTED.
- **Future extension**: a dedicated investigation<->evidence linking
  endpoint (today `evidence_refs` is a free-form JSON list, not validated
  against module 15's `Evidence` table the way `AssessmentEvidenceLink`
  validates its references); full analyst-notes/report generation
 .

### 9. Risk-assessment records
- **Responsibility**: store assessment records with explicit
  method/model-version, score, confidence, contributing factors,
  evidence references, and human-review status.
- **Owned data**: `RiskAssessment`.
- **Main APIs**: `GET /api/v1/risk-assessments`,
  `GET /api/v1/risk-assessments/{id}`,
  `POST /api/v1/risk-assessments/{id}/review`.
- **Status**: IMPLEMENTED as a *storage and review-workflow* shape only
  — seed data creates example records with
  `method = "seed_example_v0"` and an explicit confidence value, but
  there is no real scoring model. Creating a new assessment via the API
  is intentionally not exposed yet, because nothing can
  honestly produce one (Rule 3) — that's.

### 10. Audit logging
- **Responsibility**: append-only record of who did what, when, with
  what outcome.
- **Owned data**: `AuditRecord`.
- **Main APIs**: `GET /api/v1/audit` (restricted).
- **Status**: IMPLEMENTED — real writes on every user/source/
  investigation/ingestion mutation; no update or delete route exists
  for audit records, by design. Documented explicitly in
  `docs/security/SECURITY_BASELINE.md` as an append-only, hash-chained
  log: tamper-evident (`GET /api/v1/audit/integrity`,
  `app/services/audit_chain.py`), not tamper-proof. Ed25519-signed
  checkpoints of the chain head (`POST /api/v1/audit/checkpoint`,
  `/checkpoint/verify`, `app/services/audit_checkpoint.py`) also expose a
  full rewrite of history once a checkpoint is kept outside the system.

### 11. System health and operational status
- **Responsibility**: liveness/readiness, DB connectivity check.
- **Owned data**: none.
- **Main APIs**: `GET /api/v1/health/live`, `GET /api/v1/health/ready`.
- **Status**: IMPLEMENTED — `ready` actually executes a trivial query
  against the real configured database; it does not return `ready`
  unconditionally.

### 12. Dashboard aggregation
- **Responsibility**: read-only counts/summaries across the other
  modules for the Overview page.
- **Owned data**: none (aggregates others).
- **Main APIs**: `GET /api/v1/dashboard/summary`.
- **Status**: IMPLEMENTED — every number is a real `COUNT`/aggregate
  query against the real database, never a hardcoded figure (Rule 3,
  Section 11 "do not invent metrics").

## Implemented modules (additions)

Modules 3-5 above were extended in place; the two below are new logical
modules introduced.

### 13. Data quality and observability
- **Responsibility**: on-the-fly aggregate reporting over ingestion
  outcomes and raw-record validation status — never a stored/cached
  summary, always computed from the current table state.
- **Owned data**: none (aggregates `RawRecord`/`IngestionJob`).
- **Main APIs**: `GET /api/v1/data-quality/summary`,
  `GET /api/v1/data-quality/jobs-summary`.
- **Status**: IMPLEMENTED — see
  `app/services/quality_service.py`.

### 14. Event correlation
- **Responsibility**: deterministic, rule-based, fully-explainable
  candidate-relationship detection between existing events for analyst
  review. Never a merge, never an automatic promotion.
- **Owned data**: `EventCorrelation`.
- **Main APIs**: `GET /api/v1/correlation`, `GET /api/v1/correlation/{id}`,
  `POST /api/v1/correlation/recompute`,
  `POST /api/v1/correlation/{id}/review`.
- **Status**: IMPLEMENTED — see
  `app/services/correlation_service.py` and
  `docs/analytics/EVENT_CORRELATION.md`. The fusion layer adds one optional
  parameter (`time_window_seconds_by_type`) without otherwise changing
  this module — see module 19 and `docs/analytics/TEMPORAL_CORRELATION.md`.
- **Future extension**: ML-assisted/probabilistic correlation remains
  unbuilt — this module, and module 17 below, are deterministic and
  rule-based only; `model_assisted` is reserved vocabulary nothing writes
  yet (see `docs/analytics/CONFIDENCE_AND_SOURCE_RELIABILITY.md`).

## Implemented modules (additions)

Five new logical modules. See
`docs/architecture/INTELLIGENCE_FUSION_ARCHITECTURE.md` for the full
reused-vs-new rationale.

### 15. Evidence
- **Responsibility**: a bounded reference layer pointing at an existing
  Event/RawRecord/Observation, or carrying free analyst text/an external
  URI — never fetches or stores the content it references.
- **Owned data**: `Evidence`.
- **Main APIs**: `GET/POST /api/v1/evidence`, `GET/PATCH /api/v1/evidence/{id}`.
- **Status**: IMPLEMENTED — see
  `app/services/evidence_service.py` and
  `docs/data/EVIDENCE_RELATIONSHIP_MODEL.md`.

### 16. Evidence relationships
- **Responsibility**: directional, multi-entity-type (event/evidence)
  links an analyst can draw by hand or a future rule-based generator can
  propose, with a confirm/reject/uncertain/reverse review workflow —
  deliberately distinct from module 14's event-only `EventCorrelation`.
- **Owned data**: `EvidenceRelationship`.
- **Main APIs**: `GET/POST /api/v1/relationships`,
  `GET /api/v1/relationships/{id}`, `GET /api/v1/relationships/{id}/history`,
  `POST /api/v1/relationships/{id}/review|reverse`.
- **Status**: IMPLEMENTED — see
  `app/services/relationship_service.py` and
  `docs/data/EVIDENCE_RELATIONSHIP_MODEL.md`.

### 17. Conflict detection
- **Responsibility**: detect an actual, comparable disagreement between
  two events that already have a module-14 correlation row — never an
  independent all-pairs scan, never triggered by missing information.
- **Owned data**: `Conflict`.
- **Main APIs**: `GET /api/v1/conflicts`, `POST /api/v1/conflicts/detect`,
  `GET /api/v1/conflicts/{id}`, `GET /api/v1/conflicts/{id}/history`,
  `POST /api/v1/conflicts/{id}/resolve`.
- **Status**: IMPLEMENTED — see
  `app/services/conflict_service.py` and
  `docs/analytics/CONFLICT_DETECTION.md`.

### 18. Intelligence assessment
- **Responsibility**: a bounded, versioned, evidence-cited analytical
  write-up with an enforced status lifecycle and qualitative-only
  confidence — never a computed conclusion.
- **Owned data**: `Assessment`, `AssessmentEvidenceLink`,
  `AssessmentRevision`.
- **Main APIs**: `GET/POST /api/v1/assessments`,
  `GET/PATCH /api/v1/assessments/{id}`,
  `GET /api/v1/assessments/{id}/revisions`,
  `POST /api/v1/assessments/{id}/supersede`,
  `GET/POST /api/v1/assessments/{id}/evidence`.
- **Status**: IMPLEMENTED — see
  `app/services/assessment_service.py` and
  `docs/workflows/ASSESSMENT_LIFECYCLE.md`.
- **Separation of duties**: optional organization review policy
  (`GET/PUT /api/v1/organization/review-policy`): the author cannot publish.
- **Supersession**: `POST /api/v1/assessments/{id}/supersede` replaces a
  published or archived assessment with a new draft copied from it; the old
  one is kept, records the reason and links to its replacement.
- **Future extension**: a side-by-side comparison of an assessment and its
  replacement.

### 19. Fusion orchestration and evidence graph
- **Responsibility**: the one explicit, authorized entry point that
  composes module 14's correlation recompute with module 17's conflict
  detection into a single auditable `FusionJob`; plus a bounded,
  server-capped breadth-first traversal across events/evidence/
  assessments for analyst exploration.
- **Owned data**: `FusionJob` (the graph itself is computed on demand,
  never persisted).
- **Main APIs**: `POST /api/v1/fusion/run`, `GET /api/v1/fusion/jobs`,
  `GET /api/v1/fusion/jobs/{id}`, `GET /api/v1/fusion/graph`.
- **Status**: IMPLEMENTED — see
  `app/services/fusion_service.py`, `app/services/graph_service.py`,
  `docs/analytics/EVIDENCE_GRAPH.md`.

### 20. Watchlists and notifications
- **Responsibility**: per-user saved event filters matched against each
  finished ingestion job's accepted events; in-app notifications (also
  used by module 1's account-security notices and by investigation
  notices: @mentions in notes, review questions, assignment, membership,
  `app/services/collaboration_notice_service.py`).
- **Owned data**: `Watchlist`, `Notification`.
- **Main APIs**: `/api/v1/watchlists` (CRUD, `/{id}/preview`),
  `/api/v1/notifications` (`/unread-count`, `/{id}/read`, `/read-all`).
- **Dependencies**: Event management (module 4), ingestion (module 5).
- **Authorization**: `event:read` for watchlists; both private to their
  owner (another user's id answers 404); the owner's access is re-checked
  at match time.
- **Status**: IMPLEMENTED — `app/services/watchlist_service.py`;
  see `docs/workflows/WATCHLISTS_AND_NOTIFICATIONS.md`.
- **Future extension**: delivery outside the application (e-mail, webhooks).

## Documented extension points (not implemented — contracts only)

| Extension point | Owning later work | Contract document |
|---|---|---|
| Computer-vision inference | the computer-vision layer | `COMPUTER_VISION_CONTRACTS.md` |
| Tracking and trajectory management | the tracking layer | `COMPUTER_VISION_CONTRACTS.md` |
| Geospatial analysis | the geospatial layer | `GEOSPATIAL_CONTRACTS.md` |
| Edge synchronization | the edge-sync layer | `EDGE_SYNC_CONTRACTS.md` |
| Fleet management | the fleet layer | `EDGE_SYNC_CONTRACTS.md` |
| Retrieval and AI assistance | the copilot layer | `AI_ANALYTICS_CONTRACTS.md` |
| Scenario simulation | the scenario-simulation layer | `AI_ANALYTICS_CONTRACTS.md` |
| Model registry and evaluation | the MLOps layer | `AI_ANALYTICS_CONTRACTS.md` |

No circular dependencies exist between modules: routes depend on
services, services depend on models, models depend only on `app.db.base`.
Nothing in `app/models/` imports from `app/services/` or `app/api/`.
