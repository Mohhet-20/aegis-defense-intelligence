# AEGIS API Reference --
Documents only the routes that actually exist in `backend/app/api/routes/*.py` as of
Every example below is a real request/response shape produced by the
Pydantic schemas in `backend/app/schemas/*.py` -- nothing here is aspirational.

Interactive OpenAPI docs are also served live by the running backend at
`GET /api/docs` (Swagger UI) and `GET /api/openapi.json` (raw schema).

## Conventions

- Base path: `/api/v1`
- Auth: `Authorization: Bearer <access_token>` on every route except `/auth/login`,
  `/auth/login/mfa`, `/auth/refresh`, `/auth/logout` and `/health/*`.
- Errors: `{"detail": "...", "request_id": "<uuid-or-null>"}`. A validation error's
  `detail` is a list of `{"type", "loc", "msg", "input"}` objects (FastAPI/Pydantic's
  native shape) -- never a bare string in that case.
- Pagination: list endpoints return `{"items": [...], "total": <int>, "page": <int>,
  "page_size": <int>}`. `page_size` is capped at 200 server-side; a request above
  that cap is a `422`, not a silent clamp.
- Every write is also recorded as an audit record (see `GET /audit`).

## Authentication

### `POST /auth/login`

Rate-limited (`10/minute` by default; see `RATE_LIMIT_AUTH`). Locks the account for
15 minutes after 5 consecutive failures (`MAX_FAILED_LOGIN_ATTEMPTS` /
`ACCOUNT_LOCKOUT_MINUTES`).

Request:
```json
{"username_or_email": "admin", "password": "DevPassword123!"}
```

Response `200`:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer"
}
```

Response `401` (wrong password, unknown user, disabled account, or locked account --
the message for a bad credential is deliberately generic to avoid username
enumeration):
```json
{"detail": "Invalid credentials", "request_id": "9b9d5a72-..."}
```

Response `200` when the account has two-factor authentication on (no tokens yet):
```json
{"mfa_required": true, "mfa_token": "eyJhbGciOiJIUzI1NiIs...", "expires_in": 300}
```

### `POST /auth/login/mfa`

Second step. Same rate limit; wrong codes count toward the same lock-out.
```json
{"mfa_token": "eyJhbGciOiJIUzI1NiIs...", "code": "492039"}
```
`code` is a 6-digit authenticator code or a recovery code (`xxxxx-xxxxx`, any case,
spaces and dashes ignored; each works once). → `200` with the same token pair as
`/auth/login`. `401 {"detail": "Invalid or expired two-factor code"}` otherwise.

### Two-factor authentication (`/auth/mfa`, the caller's own account)

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/auth/mfa` | -- | `{"enabled", "pending", "enabled_at", "recovery_codes_remaining", "passkeys"}` |
| POST | `/auth/mfa/setup` | `{"current_password"}` | `{"secret", "otpauth_uri"}` (shown once); `409` if already on |
| POST | `/auth/mfa/enable` | `{"code"}` | `{"recovery_codes": [10 codes]}` (shown once); other sessions are signed out |
| POST | `/auth/mfa/disable` | `{"current_password", "code"}` | `204` |
| POST | `/auth/mfa/recovery-codes` | `{"current_password", "code"}` | `{"recovery_codes": [...]}`; earlier codes stop working |
| DELETE | `/users/{id}/mfa` | -- | administrators (`user:manage`): turn it off for a user in the same organization and revoke their sessions; `404` if it is not on |

All refused (`403`) for the shared accounts of a public demo (`DEMO_MODE`).

### Passkeys and security keys (`/auth/passkeys`, the caller's own account)

A passkey is a **second factor**, offered next to the authenticator app: the password is still
required first. Adding one needs two-factor sign-in on (`409` otherwise) and the current password.
The browser does the cryptography (`navigator.credentials.create()` / `.get()`); `options` follows
the W3C WebAuthn JSON shape, with binary fields base64url-encoded.

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/auth/passkeys` | -- | `[{"id", "name", "created_at", "last_used_at", "backed_up"}]` |
| POST | `/auth/passkeys/options` | `{"current_password"}` | `{"challenge_id", "options"}`, valid once for five minutes; `409` without two-factor on, at 10 passkeys, or when `WEBAUTHN_RP_ID` is unset in production |
| POST | `/auth/passkeys` | `{"challenge_id", "credential", "name"}` | `201` with the passkey; `400` if the browser's answer does not verify (wrong origin, used or expired challenge, a key already registered); audited `auth.passkey_added`, and the owner gets an account-security notice |
| PATCH | `/auth/passkeys/{id}` | `{"name"}` | the renamed passkey; `404` for anyone else's |
| POST | `/auth/passkeys/{id}/remove` | `{"current_password"}` | `204`; audited `auth.passkey_removed`, with a notice. The authenticator app keeps working |

Sign-in with a passkey, after `/auth/login` answered `{"mfa_required": true, "passkey": true, ...}`:

| Method | Path | Body | Result |
|---|---|---|---|
| POST | `/auth/login/passkey/options` | `{"mfa_token"}` | `{"challenge_id", "options"}` listing the account's passkeys |
| POST | `/auth/login/passkey` | `{"mfa_token", "challenge_id", "credential"}` | `200` with the same token pair as `/auth/login`; `401 {"detail": "The passkey was not accepted"}` otherwise, counted toward lock-out like a wrong code |

Turning two-factor off (yourself or an administrator) removes every passkey too.

### Structured analysis

Read with `investigation:read` on a case the caller can open; changes need `investigation:manage` and are
refused on archived cases (409). Every change is audited on the case (`investigation.ach_*`,
`investigation.assumption_*`, `investigation.challenge_*`).

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/investigations/{id}/ach` | -- | `{"hypotheses": [{"id", "title", "description", "status", "score": {"inconsistency", "consistency", "inconsistent_items", "rated"}}], "items": [{"id", "label", "evidence_id", "evidence_title", "evidence_grade", "weight", "ratings": {"<hypothesis id>": "CC"|"C"|"N"|"I"|"II"|"NA"}, "diagnostic"}], "ranking", "summary": {"least_inconsistent", "non_diagnostic_items", "unrated_cells", "cells"}}` |
| POST / PATCH / DELETE | `/investigations/{id}/ach/hypotheses[/{hid}]` | `{"title", "description"?}`; PATCH also `status`: `open`, `favoured`, `rejected` | the whole matrix; at most 12 hypotheses |
| POST / PATCH / DELETE | `/investigations/{id}/ach/items[/{iid}]` | `{"label", "evidence_id"?, "weight": "low"|"medium"|"high"}` | the whole matrix; evidence must be linked to this case (422); at most 60 rows |
| PUT | `/investigations/{id}/ach/ratings` | `{"item_id", "hypothesis_id", "rating"}` (`null` clears) | the whole matrix |
| GET / POST | `/investigations/{id}/assumptions` | `{"statement", "status"?, "basis"?, "wrong_if"?, "hypothesis_id"?}` | weakest first (unsupported, untested, caveated, supported); at most 40 |
| PATCH / DELETE | `/investigations/{id}/assumptions/{aid}` | any subset | a status change records who reviewed it and when |
| GET / POST | `/investigations/{id}/challenges` | `{"target_type": "case"|"hypothesis"|"assumption", "target_id"?, "body"}` | the case owner is notified (`investigation_challenge`) |
| POST | `/investigations/{id}/challenges/{cid}/respond` | `{"response", "outcome": "accepted"|"rebutted"}` | the case owner, an administrator, or anyone who may edit an unowned case; never the person who raised it (403); 409 once answered |
| POST | `/investigations/{id}/challenges/{cid}/withdraw` | -- | the raiser or an administrator |
| GET / PUT | `/evidence/{id}/grade` | `{"source_reliability": "A"–"F"|null, "info_credibility": "1"–"6"|null}` | `{"grade": "B2", "reliability_label", "credibility_label", ...}`; PUT needs `evidence:manage`, audited `evidence.graded` |
| POST | `/analysis/estimative-language` | `{"text", "stated_confidence"?: "low"|"moderate"|"high"}` | `{"terms": [{"text", "start", "end", "band": {"label", "min", "max"}}], "hedges", "findings": [{"kind": "vague"|"stacked"|"mixed"|"confidence", "sentence", "message"}], "summary"}`; stores nothing |

Scoring (Heuer): each `I` counts 1 and `II` counts 2, times the row weight (low 0.5, medium 1, high 2).
Hypotheses rank by that total, lowest first; consistent ratings only break ties. `least_inconsistent` is
null on a tie. A row is non-diagnostic when two or more hypotheses carry a rating and all are the same.

### Case continuity and oversight

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/investigations/{id}/health` | -- | `{"score": 0–100 or null, "grade": "healthy"|"watch"|"at_risk"|null, "factors": [{"key", "impact", "label", "detail", "tab"}], "last_activity_at", "idle_days"}`; `investigation:read` |
| GET / POST | `/investigations/{id}/decisions` | `{"title", "decision", "rationale"?, "alternatives"?, "supersedes_id"?}` | newest first; superseding needs an active decision (409); audited `investigation.decision_record`; at most 200 |
| POST | `/investigations/{id}/decisions/{did}/reverse` | `{"reason"}` | active decisions only (409); audited `investigation.decision_reverse` |
| GET / POST | `/investigations/{id}/handovers` | `{"to_user_id", "summary", "next_steps"?, "open_questions"?, "risks"?, "reassign": true}` | the recipient must be able to open the case and not be a viewer or the caller (422); one pending handover per case (409); stores a `snapshot`; notifies (`investigation_handover`); audited `investigation.handover_create` |
| POST | `/investigations/{id}/handovers/{hid}/acknowledge` | `{"note"?}` | the recipient only (403); notifies the sender |
| POST | `/investigations/{id}/handovers/{hid}/cancel` | -- | the sender or an administrator, while pending |
| GET | `/handovers/pending` | -- | handovers waiting for the caller, on cases they can still open |
| GET | `/investigations/stale?days=14&mine=false` | -- | in-progress visible cases idle for `days` (1–365) or more: `{"days", "total", "in_progress", "buckets", "items": [{..., "idle_days", "last_activity_at", "health_score", "health_grade"}]}` |
| GET | `/investigations/workload` | -- | `investigation:manage`; `{"people": [{"user_id", "name", "role", "open_cases", "by_priority", "overdue_cases", "due_this_week", "at_risk_cases", "stale_cases", "open_tasks", "overdue_tasks", "pending_handovers"}], "unassigned", "stale_days", "totals"}` over cases the caller can see |

Health deductions: overdue 25, due within 2 days 5, no owner 15, idle 14+ days 15 (30+ days 25), overdue
tasks 5 each (max 15), open challenges 10 each (max 20), untested or unsupported assumptions 5 each (max
15), no evidence after 3 days 10, a handover pending 2+ days 10, pending review 7+ days 10. 85+ healthy,
60–84 watch, below 60 at risk. "Last activity" is the latest of the case's update time, any audit record
about the case, and its newest note. Nothing is stored.

### Indicators & warnings, requirements, briefing and comparison

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/warnings` | `{"title", "description"?}` | problems most severe first, each with `counts`, `percent`, `level`, `trend` (points over 7 days), `last_change_at`; writing needs `investigation:manage` |
| GET / PATCH / DELETE | `/warnings/{id}` | `{"title"?, "description"?}` | the problem with `indicators` (a linked case the caller cannot open shows as `investigation_hidden`) and `events`; audited `warning.*` |
| POST | `/warnings/{id}/indicators` | `{"title", "description"?, "weight": 1–3, "status"?, "investigation_id"?}` | returns the problem |
| PATCH / DELETE | `/warnings/{id}/indicators/{iid}` | `{"title"?, "description"?, "weight"?, "investigation_id"?}` | returns the problem |
| PUT | `/warnings/{id}/indicators/{iid}/status` | `{"status", "note"?}` | records a change event; same status is a 409 |
| GET / POST | `/requirements` (`?status=`) | `{"question", "priority": 1–3, "ltiov"?, "owner_user_id"?, "code"?}` | open first, then priority and LTIOV; codes `PIR-n` are given in order and unique (409); the owner must be active and not a viewer (422) |
| PATCH / DELETE | `/requirements/{id}` | `{"question"?, "priority"?, "ltiov"?, "owner_user_id"?, "status"?, "answer"?}` | `answered` needs an answer (422); audited `requirement.*` |
| POST / DELETE | `/requirements/{id}/links`, `/requirements/{id}/links/{investigation_id}` | `{"investigation_id"}` | link or unlink a case the caller can open; cases they cannot open are only counted (`hidden_cases`) |
| GET | `/investigations/{id}/requirements` | -- | the requirements a case serves |
| GET | `/investigations/{id}/briefing` | -- | `{"title", "generated_at", "sections": [{"key", "heading", "lines"}], "markdown"}` |
| POST | `/investigations/{id}/briefing/redact` | `{"categories": ["person"|"email"|"phone"|"coordinates"|"record_id"], "terms": [], "export": false}` | `{"pieces": [{"text", "category"}], "counts", "redacted_text"}`; `export: true` needs `investigation:export` and is audited `investigation.briefing_export` with the counts |
| GET | `/investigations/compare?ids=a,b[,c]` | -- | two or three cases the caller can open (422 otherwise): `{"cases": [...], "shared": {"tags", "evidence", "records", "people", "requirements"}}` |

Level: each indicator counts its weight × 0 (not observed), 0.5 (possible) or 1 (observed, confirmed);
`percent` is that over the total weight. 70+ critical, 45+ high, 20+ elevated, else low; a confirmed
weight-3 indicator makes it at least high.

### Key judgments, chronology and collection plans

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/investigations/{id}/judgments` | `{"statement", "probability": 1–99, "confidence": "low"|"moderate"|"high", "resolve_by"?}` | newest first, each with `term` (ICD 203), `revisions`, `overdue`, `brier` once resolved; audited `investigation.judgment_record` |
| PATCH | `/investigations/{id}/judgments/{jid}` | `{"statement"?, "probability"?, "confidence"?, "resolve_by"?, "clear_resolve_by"?, "reason"?}` | open judgments only (409); a probability or confidence change adds a revision |
| POST | `/investigations/{id}/judgments/{jid}/resolve`, `/withdraw` | `{"outcome": bool, "note"?}` / `{"reason"}` | settles an open judgment (409 otherwise) |
| GET | `/judgments/calibration` | -- | `investigation:manage`; `{"organization", "mine": {"n", "brier", "skill", "base_rate", "overconfidence", "reliable", "bins"}, "people", "by_confidence", "open", "min_reliable"}` |
| GET | `/judgments/awaiting` | -- | open judgments past their resolve-by date on cases the caller can open |
| GET / POST | `/investigations/{id}/chronology` | `{"title", "starts_at", "ends_at"?, "certainty", "actors": [], "location", "evidence_id"?, "detail"?}` | `{"entries", "conflicts", "gaps", "unsupported", "span"}`; evidence must be on the case (422) |
| PATCH / DELETE | `/investigations/{id}/chronology/{eid}` | any of the fields above | returns the recomputed chronology; audited `investigation.chronology_*` |
| GET | `/collection` | -- | `{"sources", "used_sources", "rows": [{"code", "cells": {source: {"active", "reported"}}, "uncovered", "overdue", ...}], "uncovered", "overdue", "mine"}` |
| GET | `/collection/requirements/{rid}` | -- | the requirement's collection tasks |
| POST / PATCH / DELETE | `/collection`, `/collection/{tid}` | `{"requirement_id", "title", "source_type", "assigned_user_id"?, "due_date"?, "investigation_id"?}`; PATCH also `status`, `result` | open requirements only (409); the assignee must be an active non-viewer (422); `reported` needs a result (422); audited `requirement.collection_*` |

Calibration: Brier = mean of (p − outcome)²; skill = 1 − Brier / (b(1 − b)) for base rate b; overconfidence =
mean certainty on the side each judgment leaned to minus the share that came out that way (points).
Statements are listed only for cases the reader can open; the scores reveal no case content.

### Source registry, tradecraft review and actor index

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/intel-sources` | `{"codename", "kind": "human"|"technical"|"open_source"|"partner"|"document", "description"?, "stated_reliability"?: "A"–"F", "handler_user_id"?}` | sources with `record` (`graded`, `judged`, `corroborated`, `refuted`, `corroboration_rate`, `credibility`, `trend`, `flag`); code names unique ignoring case (409) |
| GET / PATCH / DELETE | `/intel-sources/{id}` | any field above plus `status` (`active`, `under_review`, `suspended`, `retired`) | detail adds the visible `evidence`; delete only without attributed evidence (409); audited `source.*` |
| GET / PUT | `/evidence/{id}/intel-source` | `{"source_id": id or null}` | the evidence's source; a retired source takes no new evidence (409) |
| GET / POST | `/investigations/{id}/tradecraft-review` | `{"ratings": {standard: {"rating": "meets"|"partially"|"not_met"|"na", "comment"}}, "summary"?}` | `{"standards", "signals", "reviews", "latest_score"}`; all nine standards required, a comment for partially / not met (422); audited `investigation.tradecraft_review` |
| GET | `/actors?q=` | -- | `{"actors": [{"name", "entries", "cases", "first_seen", "last_seen", "places", "with"}], "total", "multi_case"}` over the caller's cases |
| GET | `/actors/timeline?name=` | -- | the actor's entries across cases and `conflicts` (with `cross_case`) |

Review score: meets 2, partially 1, not met 0 over the applicable standards, as a percentage.

### Deception checks and intelligence products

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/investigations/{id}/deception-check` | `{"answers": {key: {"answer": "yes"|"partly"|"no"|"unknown", "note"?}}, "summary"?}` | `{"groups", "hints", "checks"}`; all twelve questions required (422); each check has `risk`, `level`, per-group `groups`; audited `investigation.deception_check` |
| GET / POST | `/products?status=&investigation_id=` | `{"investigation_id", "title", "bluf"?, "body"?, "marking": "unclassified"|"internal"|"restricted", "judgment_ids"?}` | products on cases the caller can open, those awaiting the caller first; created as `draft` |
| GET / PATCH / DELETE | `/products/{id}` | any field above but the case | editing in `coordination` starts a new version and asks every coordinator again; published or withdrawn products are fixed (409); only drafts are deleted |
| POST | `/products/{id}/coordination` | `{"user_ids": [...]}` (1–10) | coordinators must be active, non-viewer and able to open the case, never the author (422); they are notified |
| POST | `/products/{id}/respond` | `{"position": "concur"|"concur_with_comment"|"non_concur", "comment"}` | coordinators only (403); a comment is required unless concurring; a non-concurrence becomes an `alternative_views` entry |
| POST | `/products/{id}/publish` | -- | needs coordination and an answer from every coordinator to the current version (409) |
| POST | `/products/{id}/withdraw` | `{"reason"}` | published products only |
| GET | `/products/{id}/export` | -- | Markdown with the marking top and bottom, key judgments in ICD 203 words, coordination and alternative views; audited `product.export` |

Deception risk: yes 2, partly 1, unknown 1, no 0, as a percentage of the maximum; under 25 low, under 50 moderate, else high.

### Pre-mortem and alternative futures

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/investigations/{id}/premortem` | `{"text", "category": "evidence"|"source"|"assumption"|"deception"|"bias"|"events"|"other", "likelihood": 1–3, "impact": 1–3, "mitigation"?, "signpost"?}` | `{"causes", "summary", "categories"}`; causes open first by risk (likelihood × impact); `summary` has `grid[likelihood-1][impact-1]` of open causes, `high` (risk ≥ 6), `unmitigated_high`, `watched`, `categories` |
| PATCH / DELETE | `/investigations/{id}/premortem/{cause_id}` | any field above plus `status` (`open`, `mitigated`, `dismissed`) | the pre-mortem; `mitigated` needs a mitigation (422) |
| POST | `/investigations/{id}/premortem/{cause_id}/watch` | `{"problem_id", "weight": 1–3}` | adds the signpost as a `not_observed` indicator on the warning problem, linked to the case; needs a signpost (422); once only (409) |
| GET / POST | `/investigations/{id}/scenarios` | `{"focal_question", "x": {"name", "low", "high"}, "y": {...}, "quadrants"?: {"high_high"|"low_high"|"low_low"|"high_low": {"title", "narrative", "signposts"}}}` | matrices with `trajectory` (each point's `quadrant`), `current` and `drift` (`distance`, `from_quadrant`, `to_quadrant`, `crossed`); axes must differ (422); at most 5 per case |
| PATCH / DELETE | `/investigations/{id}/scenarios/{matrix_id}` | any field above; `quadrants` merges per future | |
| POST | `/investigations/{id}/scenarios/{matrix_id}/position` | `{"x": -100–100, "y": -100–100, "note"}` | appends a position (the note is required); quadrant from the signs, 0 counting as high |

All audited `foresight.*`.

### Bayesian evidence ledger and reporting chains

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/investigations/{id}/judgments/{judgment_id}/bayes` | `{"evidence_id"?, "label"?, "p_if_true": 1–99, "p_if_false": 1–99, "note"?}` | `{"prior", "stated", "implied", "gap", "gap_flag", "entries", "most_diagnostic", "non_diagnostic"}`; each entry has `lr`, `diagnosticity`, `before`, `after`, `direction`; open judgments only (409); a label or evidence is required (422); audited `judgment.bayes_add` |
| DELETE | `/investigations/{id}/judgments/{judgment_id}/bayes/{entry_id}` | -- | the ledger |
| GET | `/investigations/{id}/reporting-chains` | -- | `{"apparent", "independent", "shared_clusters", "clusters", "cycles", "false_confirmations", "links", "nodes"}` over evidence the caller can see |
| GET / POST | `/evidence/{id}/reporting-links` | `{"source_evidence_id", "relation": "repeats"|"cites"|"same_origin", "note"?}` | `{"sources", "repeated_by"}`; not to itself (422), once per pair (409); audited `evidence.reporting_link` |
| DELETE | `/evidence/{id}/reporting-links/{link_id}` | -- | the remaining links; audited `evidence.reporting_unlink` |

### Argument maps and pattern of life

| Method | Path | Body | Result |
|---|---|---|---|
| GET / POST | `/investigations/{id}/argument-map` | `{"kind": "claim"|"reason"|"objection"|"rebuttal"|"evidence", "parent_id"?, "text"?, "evidence_id"?, "strength": 1–3}` | `{"nodes", "claims"}`; nodes carry `standing`; claims carry `verdict`, `unanswered_objections`, `ungrounded_reasons`; a claim is a root, a reason goes under a claim or reason, an objection under a claim, reason or rebuttal, a rebuttal under an objection, evidence under a reason, objection or rebuttal (422 otherwise); audited `investigation.argument_*` |
| PATCH / DELETE | `/investigations/{id}/argument-map/{node_id}` | `{"text"?, "strength"?}` | the map; delete removes the subtree |
| GET | `/investigations/{id}/pattern-of-life?tz_offset=&actor=` | -- | `{"grid"[7][24], "by_day", "by_hour", "total", "peak", "quiet", "off_pattern", "actors"}`; `tz_offset` in minutes east of UTC (-720 to 840) |
| GET | `/actors/pattern-of-life?name=&tz_offset=` | -- | the same for one actor across the caller's cases, with `cases` |

Off pattern: with 10 or more entries, those in an hour holding under 10% of entries and at most a tenth of the busiest hour.

Ledger: odds from the first estimate times each `p_if_true / p_if_false`; |log10 ratio| under 0.1 is non-diagnostic; a gap of 15 points is flagged. Chains: links are followed to their origins (reports citing nothing further); a loop counts as one origin and is listed in `cycles`.

### Case policy (`/organization/case-policy`)

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/organization/case-policy` | -- | `{"due_days": {"low": null, "normal": null, "high": null, "urgent": null}, "close_requires_tasks_done": false, "close_requires_challenges_answered": false}`; any role with `investigation:read` |
| PUT | `/organization/case-policy` | the same shape (a priority left out means no default) | `user:manage`; days 0–365 or null (`422` otherwise); audited `org.case_policy_updated` with before/after when it changes |

`due_days`: a new investigation created without a `due_date` (the field left out, not sent as null)
gets one that many days from today, by its priority (also when the priority comes from a template, and
for follow-up cases). Copied onto the case, so changing the policy never moves existing due dates.

`close_requires_challenges_answered`: closing a case with an open analytic challenge is refused (409).
`close_requires_tasks_done`: closing a case with open tasks (by `/close`, `/transition` or `PATCH
status`) answers `409` with the number of open tasks.

### Review policy (`/organization/review-policy`)

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/organization/review-policy` | -- | `{"assessment_publish_requires_second_person": false}`; any role with `assessment:read` |
| PUT | `/organization/review-policy` | the same shape | `user:manage`; audited `org.review_policy_updated` with before/after when it changes |

When it is on, `PATCH /assessments/{id}` with `{"status": "published"}` by the assessment's author
answers `403` ("requires a second person to publish"); anyone else with `assessment:manage`,
administrators included, can publish it, and an administrator who wrote it is refused too.
Other edits and moves are unaffected.

### Required two-factor policy (`/organization/security-policy`, `user:manage`)

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/organization/security-policy` | -- | `{"mfa_required_roles": [...], "coverage": [{"role", "required", "active_users", "enrolled"}]}` |
| PUT | `/organization/security-policy` | `{"mfa_required_roles": ["administrator", ...]}` | the same shape; `409` if the caller would require it of their own role without having it on; `422` for an unknown role; audited `org.security_policy_updated` with before/after |

A user in a required role without two-factor on receives tokens with
`"mfa_enrolment_required": true` from `/auth/login`, `/auth/refresh` and `/auth/me`. That access
token reaches only `GET /auth/me`, `GET /auth/mfa`, `POST /auth/mfa/setup`, `POST /auth/mfa/enable`,
`GET /auth/sessions` and `POST /auth/revoke-sessions`; every other route answers `403` with the
header `X-Aegis-Mfa-Enrolment: required`. After `/auth/mfa/enable`, call `/auth/refresh` for an
unrestricted token. The policy is re-read at every sign-in and refresh, so a change reaches signed-in
users within one access-token lifetime. Shared public-demo accounts are exempt.

### `POST /auth/refresh`

```json
{"refresh_token": "eyJhbGciOiJIUzI1NiIs..."}
```
→ `200` with a new `{"access_token", "refresh_token", "token_type"}` pair. `401` if
the token is expired, malformed, or is actually an access token.

### `GET /auth/me`

No body. Returns the caller's own profile:
```json
{
  "id": "05c6d792-...", "username": "admin", "email": "admin@aegis-demo.example.com",
  "display_name": "Demo Administrator", "role": "administrator",
  "organization_id": "f963fccf-...", "is_active": true,
  "last_login_at": "2026-10-13T04:38:48Z"
}
```

## Users

Requires `user:read` (list/get) or `user:manage` (create/update) -- administrator
only by default (see Section 9 role table in `docs/architecture/MODULE_CATALOG.md`).

| Method | Path | Permission |
|---|---|---|
| GET | `/users` | `user:read` |
| POST | `/users` | `user:manage` |
| GET | `/users/{user_id}` | `user:read` |
| PATCH | `/users/{user_id}` | `user:manage` |

`POST /users` request:
```json
{"username": "newanalyst", "email": "newanalyst@example.com", "display_name": "New Analyst", "password": "SomePassword123!", "role": "analyst"}
```
`409` if the username or email is already taken. `422` if `role` is not one of
`administrator`, `analyst`, `investigator`, `viewer`.

`PATCH /users/{user_id}` accepts any subset of `{"display_name", "role",
"is_active"}`. Deactivating a user (`is_active: false`) takes effect immediately --
their next login attempt gets `401 Account is disabled`.

## Data Sources

| Method | Path | Permission |
|---|---|---|
| GET | `/sources` | `source:read` |
| POST | `/sources` | `source:manage` |
| GET | `/sources/{source_id}` | `source:read` |
| PATCH | `/sources/{source_id}` | `source:manage` |

`POST /sources`:
```json
{"name": "Perimeter Feed", "source_type": "manual", "description": "optional", "reliability_weight": 1.0, "config_metadata": {}}
```
Response includes `last_ingestion_attempt_at` / `last_ingestion_success_at`
(`null` until a real ingestion job runs against it) and `status` (`active` /
`inactive` / `error`).

## Assets

| Method | Path | Permission |
|---|---|---|
| GET | `/assets` | `asset:read` |
| POST | `/assets` | `asset:manage` |
| GET | `/assets/{asset_id}` | `asset:read` |
| PATCH | `/assets/{asset_id}` | `asset:manage` |

`POST /assets`:
```json
{"name": "North Gate Checkpoint", "entity_type": "facility", "latitude": 38.8977, "longitude": -77.0365}
```
`latitude`/`longitude` are both optional -- omit both rather than sending `0`.
Providing only one, or a value outside `[-90, 90]` / `[-180, 180]`, is a `422`.

## Sensors

| Method | Path | Permission |
|---|---|---|
| GET | `/sensors` | `sensor:read` |
| POST | `/sensors` | `sensor:manage` |
| GET | `/sensors/{sensor_id}` | `sensor:read` |
| PATCH | `/sensors/{sensor_id}` | `sensor:manage` |

A newly-created sensor always starts with `"status": "unknown"` regardless of what
the request body contains -- a sensor's operational status is only meaningful once
it has actually reported in. Valid statuses: `active`, `inactive`, `fault`,
`unknown`.

## Observations

| Method | Path | Permission |
|---|---|---|
| GET | `/observations?sensor_id=<optional>` | `observation:read` |

Read-only -- observations are written/future sensor
integrations, not through a public create endpoint yet.

## Events

| Method | Path | Permission |
|---|---|---|
| GET | `/events?q=&event_type=&source_id=&priority=&data_origin=` | `event:read` |
| GET | `/events/export?format=csv\|json&` (same filters) | `data:export`; audited as `event.export` with the filters |
| GET | `/events/{event_id}` | `event:read` |

`q` is a keyword search: every word (at most 8, 200 characters in all) must appear in the title or the
description, case-insensitive, with `%` and `_` matched literally. It is the same rule watchlist keywords
use, so *Watch this search* in the Event Explorer makes a watchlist that matches what the search showed.

Events are created only through the ingestion pipeline (below), never directly --
there is no `POST /events`. Response shape:
```json
{
  "id": "...", "source_id": "...", "external_id": "upload-1",
  "event_type": "perimeter_motion", "title": "Motion detected near North Gate",
  "observed_at": "2026-01-01T00:00:00Z", "ingested_at": "2026-01-01T00:00:31Z",
  "latitude": 38.8977, "longitude": -77.0365,
  "source_severity": "medium", "priority": "normal", "confidence": 0.62,
  "data_origin": "synthetic_demo", "classification": "unclassified",
  "processing_status": "ingested", "ingestion_job_id": "..."
}
```
Note the three distinct fields: `source_severity` (the source's own scale,
untouched), `priority` (this platform's triage), `confidence` (only ever set with a
real basis -- `null` otherwise, never a fabricated number).

## Ingestion

| Method | Path | Permission |
|---|---|---|
| GET | `/ingestion/jobs` | `ingestion:read` |
| POST | `/ingestion/jobs` | `ingestion:run` |

`POST /ingestion/jobs` is a `multipart/form-data` request with two fields:
`source_id` (form field, not query param) and `file` (`.json` or `.csv`, ≤5MB).

Response `201` (the job always returns `201`, even when every record in the file
was rejected -- the job itself was created and run; look at `status` and
`error_summary` for the real outcome):
```json
{
  "id": "7b2742e8-...", "source_id": "593aeb24-...", "job_type": "json_upload",
  "status": "completed_with_errors",
  "accepted_count": 1, "rejected_count": 2, "duplicate_count": 1, "skipped_count": 0,
  "error_summary": [
    {"index": 1, "error": "missing required field(s): ['observed_at']"},
    {"index": 2, "error": "coordinate out of range: lat=999.0, lon=20.0"}
  ]
}
```

`status` values: `completed` (no rejects), `completed_with_errors` (at least one
reject, but the job still ran), `failed` (the file itself couldn't be parsed at
all -- unsupported extension, invalid JSON, oversized). A record's `external_id`
(or, if absent, a SHA-256 hash of its own content) is used to detect duplicates
both within the same upload and against previously-ingested events for that
source -- never silently re-accepted, never a hard failure either.

Records uploaded through this endpoint are always stored with
`"data_origin": "user_upload"` -- never `"synthetic_demo"`, which is reserved for
`scripts/seed.py`'s own rows.

## Investigations

| Method | Path | Permission |
|---|---|---|
| GET | `/investigations?status=<optional>` | `investigation:read` |
| POST | `/investigations` | `investigation:manage` |
| GET | `/investigations/{id}` | `investigation:read` |
| PATCH | `/investigations/{id}` | `investigation:manage` |

`POST /investigations`:
```json
{"title": "Repeated loitering near North Gate", "priority": "high", "linked_event_ids": ["..."]}
```
New investigations start `"status": "open"` and `"review_status": "not_reviewed"`.
`PATCH` accepts any subset of `{"title", "description", "status", "priority",
"assigned_user_id", "linked_event_ids", "evidence_refs", "review_status",
"resolution_notes"}`.

## Risk Assessments

| Method | Path | Permission |
|---|---|---|
| GET | `/risk-assessments?human_review_status=<optional>` | `risk:read` |
| GET | `/risk-assessments/{id}` | `risk:read` |
| POST | `/risk-assessments/{id}/review` | `risk:review` |

Read-only creation (seeded examples only; there is no real scoring
model yet -- see `docs/architecture/AI_ANALYTICS_CONTRACTS.md`). Every row carries
`method` (attribution -- never a bare score), `score_scale` (always
`"0-100 (uncalibrated; see docs/architecture/AI_ANALYTICS_CONTRACTS.md)"`), and
starts `"human_review_status": "pending"`.

`POST /risk-assessments/{id}/review`:
```json
{"human_review_status": "confirmed", "reviewer_notes": "optional"}
```
`human_review_status` must be one of `confirmed`, `overridden`, `dismissed` --
`pending` is rejected (`422`) as a review target, since "review" must be a real
decision, never a no-op back to the starting state.

## Audit

| Method | Path | Permission |
|---|---|---|
| GET | `/audit` | `audit:read` (administrator only by default) |

Returns this organization's records only; system-level records (`organization_id`
`null`, e.g. a failed login against an unknown username) are never returned through
the API. Each record carries `chain_seq` and `record_hash`, its link in the
organization's tamper-evident hash chain.

| GET | `/audit/integrity` | `audit:read` |

Recomputes the organization's chain: `intact`, `rows_checked`, `head_seq`, `head_hash`,
`unchained_rows`, `first_failure` -- see `docs/security/AUDIT_GOVERNANCE.md`.

| Method | Path | Permission | Result |
|---|---|---|---|
| GET | `/audit/checkpoint/public-key` | `audit:read` | `{"algorithm": "Ed25519", "key_id", "public_key" (base64url raw), "public_key_pem"}` |
| POST | `/audit/checkpoint` | `audit:read` | `201` signed checkpoint `{"version", "algorithm", "chain_key", "head_seq", "head_hash", "issued_at", "key_id", "signature", "public_key"}`; `409` while the chain is broken or empty; audited `audit.checkpoint_issued` |
| POST | `/audit/checkpoint/verify` | `audit:read` | body: a saved checkpoint. `{"valid", "signature_valid", "issued_by_this_server", "history_matches", "chain_intact", "current_head_seq", "detail"}` |

The signature covers the compact, key-sorted JSON of `version, algorithm, chain_key, head_seq,
head_hash, issued_at, key_id`. `scripts/verify_audit_checkpoint.py checkpoint.json --public-key KEY`
checks it offline.

## Quick search

| Method | Path | Permission |
|---|---|---|
| GET | `/search/quick?q=` | any authenticated user; each record type is searched only if the caller holds its read permission |

Backs the command palette (Ctrl+K). `q` needs at least 2 characters (shorter returns `[]`) and is
matched case-insensitively against the record's title or name; a 6–36 character hex/UUID fragment
also matches record ids by prefix. Up to 5 hits per type, prefix matches first, then most recently
updated. Types: investigation, event, assessment, evidence, sensor, data source, asset, media,
scenario and model. Visibility follows the same rules as the list pages: restricted investigations
need membership, evidence follows its investigation, scenarios follow their investigation and are
flagged `simulated`, and models follow MLOps visibility.

```json
[{"type": "event", "type_label": "Event", "id": "…", "title": "Convoy sighting", "detail": "high",
  "url": "/events/…", "simulated": false}]
```

## Watchlists and notifications

Watchlists are private to their owner (another user's id answers `404`). They need `event:read`.
How matching and digests work, and the limits: `docs/workflows/WATCHLISTS_AND_NOTIFICATIONS.md`.

| Method | Path | Body / result |
|---|---|---|
| GET | `/watchlists` | the caller's watchlists |
| POST | `/watchlists` | `{"name", "keywords", "priorities": [...], "event_types": [...], "source_id", "is_active"}` → `201`; at least one condition; at most 25 per user, 8 keywords; audited `watchlist.created` |
| GET / PUT / DELETE | `/watchlists/{id}` | read, replace (audited `watchlist.updated`), delete (`watchlist.deleted`) |
| GET | `/watchlists/{id}/preview` | `{"days": 30, "total", "events": [...]}`: what it matched in the last 30 days (newest 20) |
| GET | `/notifications?unread=&limit=&category=` | the caller's notifications, newest first (`limit` 1–100; `category` one of `watchlist`, `investigation`, `security`) |
| GET | `/notifications/unread-count` | `{"unread"}` |
| GET / PUT | `/notifications/preferences` | `{"options": [{"kind", "label", "description", "muted"}]}`; PUT `{"muted": [kinds]}` replaces the muted set. Only `investigation_activity`, `investigation_status` and `investigation_member` can be muted; any other kind answers `422` |
| POST | `/notifications/{id}/read` | `204` |
| POST | `/notifications/read-all` | `{"unread": 0}` |

### Saved views

A person's own named filter sets for a list page, so a view follows them between browsers. Private:
another user's id answers `404`. Any signed-in user. Not audited (nothing anyone else sees changes).

| Method | Path | Body / result |
|---|---|---|
| GET | `/saved-views?page=investigations` | the caller's views for that page, by name: `[{"id", "page", "name", "query", "created_at", "updated_at"}]` |
| POST | `/saved-views` | `{"page", "name", "query"}` → `201`. `query` is the page's address query; only that page's filters are accepted (`investigations`: `q`, `status`, `priority`, `show`, `sort`; anything else `422`). Stored sorted. The same name again (any case) replaces that view's query; at most 20 per page (`409`) |
| DELETE | `/saved-views/{id}` | `204` |

Every keyword must appear in the title or description (case-insensitive; `%` and `_` are literal).
Priorities, event types and the source each narrow the match. Matching runs after each ingestion job
on that job's accepted events: up to 3 matches give one notification each (`watchlist_match`, linking to
the event); more give one `watchlist_digest` linking to `/watchlists/{id}`.

## Dashboard

| Method | Path | Permission |
|---|---|---|
| GET | `/dashboard/summary` | any authenticated user |

```json
{
  "total_events": 6, "events_last_24h": 2, "open_investigations": 1,
  "active_sources": 1, "active_sensors": 2, "pending_risk_reviews": 2,
  "ingestion_jobs_last_24h": 3, "synthetic_data_present": true
}
```
Every field is a real `COUNT()`/aggregate query run at response time -- never a
cached or hardcoded figure.

## Health

| Method | Path | Auth |
|---|---|---|
| GET | `/health/live` | none |
| GET | `/health/ready` | none |

`/health/live` → `{"status": "alive"}` always (process is up). `/health/ready` →
`{"status": "ready", "checks": {"database": "ok"}}` with HTTP `200`, or
`{"status": "not_ready", "checks": {"database": "error"}}` with HTTP `503` if a
real `SELECT 1` against the database fails.


## Additions

Model outputs, explanations, model evaluations, assessment scoring and review routes are documented in
[`ANALYTICS_API.md`](ANALYTICS_API.md). New permissions: `analytics:read`, `analytics:evaluate`,
`assessment:review`.


## Additions

Investigation lifecycle, members, links, evidence registration/integrity/provenance, timeline, notes, search,
relationships, export and dashboard routes are documented in
[`INVESTIGATION_WORKSPACE_API.md`](INVESTIGATION_WORKSPACE_API.md). New permission: `investigation:export`.
`GET /investigations` gained filters/sorting; `PATCH /investigations/{id}` status changes now follow the transition rules.
