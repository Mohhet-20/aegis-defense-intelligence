# Changelog

Versioning follows [Semantic Versioning](https://semver.org/): MAJOR for incompatible API or
schema changes that need operator action beyond `alembic upgrade head`, MINOR for features,
PATCH for fixes. Pre-releases use `-rc.N`. The version lives in `frontend/package.json` and in
the release tag. Each entry says whether a database migration is required.


## [Unreleased] -- 1.1.0

**Database migration required:** `alembic upgrade head` (twenty-three non-destructive revisions, `d17auth5e55`,
`e18aud1tcha1n`, `f19mfat0tp01`, `g20mfap0l1cy`, `h21watchl1st`, `i22passkeys1`, `j23reviewp0l`, `k24f0ll0w01`, `l25n0t1fpref`, `m26dued4te01`, `n27tasks0001`, `o28orgtmpl01`, `p29savedvw01`, `q30casepol01`, `r31analysis1`, `s32contin01`, `t33warnpir1`, `u34tradecr1`, `v35srcrevw1`, `w36products1`, `x37foresight1`, `y38bayeschain1` and `z39argmap1`; new tables, nullable columns, two
columns with an empty default and one boolean defaulting to false only). New backend dependencies:
`cryptography`, `webauthn`. Production: set `MFA_ENCRYPTION_KEY` before anyone enrols in two-factor authentication, and `WEBAUTHN_RP_ID` to allow passkeys. After the upgrade every browser signs in once
more: refresh tokens issued before rotation existed are refused.

### Added
- **YOLOX-Tiny detector** (`yolox_tiny_coco`, Megvii, Apache-2.0): official ONNX export run through OpenCV
  DNN, SHA-256-pinned like SSD, now the default for the demo and the evaluation page. On the 200-photo
  COCO sample: mAP@0.5 **0.671** vs 0.461 for SSD-MobileNet (person recall 0.57 vs 0.44), ~113 ms/image on
  CPU. `docs/ml/MODEL_ADAPTERS.md` explains the choice (licence, ONNX support, Nano/S variants measured).
- **Refresh-token rotation with reuse detection** (RFC 9700): refresh tokens are single-use; replaying
  a used one revokes its whole session and is audited as `auth.refresh_reuse_detected`; a 30-second grace
  (`REFRESH_REUSE_GRACE_SECONDS`) covers tabs refreshing at once. Access tokens carry their session id,
  so revoking a session stops them immediately.
- **Per-device sessions:** `GET /auth/sessions`, `DELETE /auth/sessions/{id}`; logout now ends the
  session on the server.
- **Account page** (click your name): profile, password change, active sessions with per-device sign-out
  and "sign out everywhere". Before this, password change and session revocation had no UI.
- **Two-factor authentication (TOTP)**, opt-in from *My Account* or required per role (below): QR-code enrolment confirmed with a code,
  ten single-use recovery codes, sign-in in two steps (`/auth/login` returns a short-lived challenge,
  `/auth/login/mfa` takes the code). Codes are single-use per 30-second step (atomic), wrong codes count
  toward the lock-out, secrets are AES-256-GCM encrypted bound to the user. Administrators see who has it
  on and can turn it off for a user who lost their device (`DELETE /users/{id}/mfa`).
- **Required two-factor policy:** *Access Administration → Two-factor policy* chooses the roles that must
  use two-factor sign-in (`GET/PUT /organization/security-policy`, audited), with per-role counts of who
  has it on and a warning of how many people a change sends to setup. Members without it get an
  enrolment-only session the server limits to the setup endpoints, and see a setup screen instead of the
  app; finishing setup lifts the restriction without signing in again. Migration `g20mfap0l1cy` adds
  `organizations.mfa_required_roles` (empty: nothing changes until an administrator opts in).
- **Watchlists and notifications:** save an event filter (keywords, priority, event type, source) under
  *Watchlists*. After each ingestion job, newly accepted events that match raise an in-app notification
  (the header bell, with an unread count). More than three matches from one job become a single digest.
  Watchlists are private to their owner, the owner's access is re-checked at match time, each user keeps
  their newest 500 notifications, and nothing is sent outside the application. Migration `h21watchl1st`.
- **Event Explorer search:** keyword search (`q` on `GET /events` and the export), priority and source filters,
  and every filter kept in the URL, so a search can be bookmarked or shared and the back button works.
  *Watch this search* turns the current filters into a watchlist with the same matching rule.
- **Account-security notices:** the bell also tells people about their own account: a sign-in from a
  browser and OS the account has not used, a recovery-code sign-in, a password change or reset,
  two-factor turned off, an administrator signing them out, and a session ended because its refresh
  token was replayed. Shown with an *Account security* tag; in-app only.
- **@mentions and investigation notices:** writing `@username` in an investigation note notifies that
  person in the app, with suggestions while typing and mentions highlighted in saved notes. Being asked
  a review question, assigned an investigation or added as a member also raises a notice (tagged
  *Investigation*), as does a case being sent to you for review or closed, archived or reopened, with
  the reason. Only people who can open the investigation are told, so a mention never reveals a
  restricted case. The Notifications page filters by kind (investigations, watchlists, account
  security; `?category=` on the API). The investigation tab is now in the address (`?tab=notes`), so a notice opens the
  right tab and tabs can be linked; tab buttons announce the current one to screen readers.
- **Review policy: two-person publishing.** Administrators can require that an assessment be
  published by someone other than its author (*Access Administration → Review policy*,
  `GET/PUT /organization/review-policy`). Off by default; binds administrators too; audited.
  The assessment page tells the author why *Publish* is not offered.
- **Follow an investigation:** a *Follow* button on each investigation; followers are told about new
  notes and status changes, and *My Work* lists followed cases (`GET/PUT/DELETE /investigations/{id}/follow`).
  Following needs read access to the case, and access is checked again for every notice. The investigations
  list gains a *Show* filter: assigned to me, I review, I follow (`followed_by_me=true`). The list's
  filters, sort and page are kept in the address, so a view can be bookmarked or shared and survives
  reload and Back.
- **Investigation tasks:** a checklist on each case's *Overview*: add a task, give it to someone who can open
  the case and a due date, tick it off. The assignee is notified and finds it under *Tasks for you* in
  *My Work* (and in the dashboard banner). Every change is audited; an archived case's tasks are read-only
  (`/investigations/{id}/tasks`).
- **Investigation templates:** start a case from *Perimeter intrusion*, *Sensor fault or data gap*,
  *Suspicious vessel or vehicle* or *Equipment or power failure*. The template fills priority, tags and
  purpose where you left them blank and adds a starter checklist of tasks (`GET /investigations/templates`,
  `template` on create).
- **Organization templates:** administrators add their own investigation templates next to the built-in
  ones (*Access Administration → Case templates*, `POST/PATCH/DELETE /investigations/templates`): name,
  description, priority, tags, purpose and up to 20 tasks. They appear under *Your organization* in
  *Start from*, are never visible to other organizations, and every change is audited. Cases copy the
  values, so editing or deleting a template does not change existing cases.
- *My Work*: the "N assigned cases are overdue" line links to your assigned cases sorted by due date.
- **Bulk actions on the investigations list:** select cases (or all on the page) and set their priority,
  assignee or due date, or add or remove a tag, in one step (`POST /investigations/bulk-update`). Each case
  is checked on its own; the result says how many were updated, already had the value, or were skipped and
  why (archived, not visible to you, too many tags). Every changed case gets its own audit record. Case
  titles in the list are now links, so a case can be opened from the keyboard.
- **Saved views:** name the investigations list's current filters and sort (*Save current view*) and
  get them back with one click; the view matching the current filters is highlighted. Views are personal,
  kept on the server so they follow you between browsers, and store only the filters, never results
  (`GET/POST/DELETE /saved-views`).
- **Related investigations:** link cases as *related*, *duplicate* or *follow-up*, with an optional note,
  from the *Related investigations* card on a case's *Overview* (find a case by title). Each side reads
  naturally ("Duplicate of" / "Has duplicate"), and a link to a restricted case you cannot open is only
  counted, never named (`/investigations/{id}/relations`).
- **Follow-up cases:** *Open a follow-up case* starts a new investigation that continues this one, with its
  description, priority, tags, purpose and team, optionally its open tasks, linked back to the original.
  Works on closed and archived cases (`POST /investigations/{id}/follow-up`).
- **Case policy:** administrators can set a default due date per priority (for example urgent in 2 days),
  used when a case is created without one, and can require every task to be done before a case is closed
  (*Access Administration → Case policy*, `GET/PUT /organization/case-policy`; audited). The new-case form
  says what the default will be.
- **Structured analysis (*Analysis* tab on every case)**, the analytic tradecraft intelligence analysts are
  taught, built into the case instead of a separate spreadsheet (migration `r31analysis1`):
  - **Analysis of Competing Hypotheses (ACH):** hypotheses as columns, evidence or arguments as rows
    (optionally tied to evidence linked to the case, with its source grade), each cell rated CC/C/N/I/II/NA.
    The server scores weighted inconsistency (Heuer: the hypothesis with the least evidence against it
    leads, consistency only breaks ties), flags non-diagnostic rows (rated the same everywhere), reports
    unrated cells and says when the matrix does not separate the hypotheses. Rejected hypotheses stay
    visible but leave the ranking (`/investigations/{id}/ach`, hypotheses, items, ratings; audited).
  - **Key assumptions check:** what the conclusion depends on, what it rests on, what would prove it
    wrong, and whether it is untested, supported, caveated or unsupported; weakest first.
  - **Devil's-advocate challenges:** anyone who may edit can formally challenge the case's conclusion, a
    hypothesis or an assumption; the case owner is notified and answers on the record (accepted or
    rebutted; never the person who raised it). A new case-policy option refuses to close a case while a
    challenge is open (`close_requires_challenges_answered`).
  - **Estimative-language check:** paste a judgement and see each probability word mapped to the ICD 203
    scale (e.g. "very likely" = 80–95%), vague hedges ("may", "could possibly") highlighted, and sentences
    that stack hedges, mix distant estimates, or claim near-certainty with low confidence flagged. Stores
    nothing (`POST /analysis/estimative-language`).
- **Case health score** on every case's *Overview*: a transparent 0–100 score that starts at 100 and loses
  points for each problem, each listed with its reason and a link to the tab where it is fixed (overdue or
  due soon, no owner, idle 14+/30+ days, overdue tasks, unanswered challenges, unchecked assumptions, no
  evidence, an unacknowledged handover, a review waiting a week). Healthy / watch / at risk; closed and
  archived cases are not scored (`GET /investigations/{id}/health`).
- **Handover briefs** (*Handover & decisions* tab): pass a case to someone who can open it with a written
  brief (where it stands, next steps, open questions, risks) plus an automatic snapshot of its state
  (health, open tasks and challenges, unchecked assumptions, leading hypothesis), optionally making them the
  owner. They are notified, see it under *My Work → Handed over to you*, and acknowledge it with an optional
  note; the sender is told. One handover waits at a time; the sender can cancel it (migration `s32contin01`).
- **Decision log:** an append-only record of what was decided on a case, why, and what else was considered.
  A decision is never edited: a newer one supersedes it (both stay, linked) or it is reversed with a reason.
- **Stale cases** page: cases still in progress with no activity for 7/14/30/60 days, longest idle first,
  with their health, owner and age buckets (`GET /investigations/stale`).
- **Workload** page: per person, open cases split by priority, overdue and due-this-week cases, at-risk and
  idle cases, open and overdue tasks and handovers waiting, plus the unassigned pile; counts cover the
  cases the viewer can open (`GET /investigations/workload`, `investigation:manage`).
- **Source registry** (*Source Registry*): register sources by code name with their kind, status, handler and
  credited reliability (A–F), and attribute evidence to them from the evidence panel. Each source's track
  record is computed from how its reporting was graded: corroboration rate (graded 1–2), refuted reports,
  the credibility spread and a month-by-month chart. Sources whose record disagrees with their credited
  reliability are flagged (credited A/B but under half corroborated, or C–F with 80%+). A source with
  attributed evidence is retired, not deleted (migration `v35srcrevw1`).
- **ICD 203 tradecraft review** (*Analysis* tab): rate the case against the nine analytic standards (meets,
  partially, not met, not applicable; what is missing must be said), scored as a percentage; self-reviews
  are marked. Beside each standard the platform shows a signal from the case itself (graded evidence,
  probabilistic judgments, recorded assumptions, competing hypotheses, linked requirements, unanswered
  challenges, revised judgments and decisions, judgment accuracy, chronology).
- **Actor index** (*Actor Index*): every person, vehicle or group named in case chronologies, across the
  cases you can open, with how many cases and entries mention them, their usual places and companions. An
  actor's timeline merges every case and flags the same actor in two places at once *across cases*.
- **Deception check** (*Analysis* tab): twelve questions in the four classic groups (motive, opportunity and
  means; past opposition practices; manipulability of sources; evaluation of evidence), answered yes,
  partly, no or unknown with notes. Scored as a risk percentage with a bar per group; "unknown" counts as
  half a yes. The platform suggests answers from the case: single-source reporting, doubtful grades, and
  sources with a weak or questioned record (migration `w36products1`).
- **Intelligence products with coordination and dissent** (*Products*): draft an assessment from a case with
  a bottom line, key judgments chosen from the case and a handling marking, send it to colleagues who
  concur, concur with comment, or do not concur and say why. Editing in coordination starts a new version
  and asks again; earlier answers stay on the record. Publishing needs every coordinator's answer, and each
  non-concurrence is carried as an *alternative view* in the product and its marked Markdown download.
  Published products are withdrawn with a reason, never edited.
- **Pre-mortem** (*Foresight* tab): assume the case's assessment has proved wrong and list why. Each cause has
  a category, likelihood and impact (1–3, risk = their product), a mitigation and a signpost. A 3×3 heat grid
  counts open causes and filters the list; high risks with no mitigation are called out. A cause's signpost
  can be put on an indicators & warnings board in one step, linked back to the case, so it is watched
  rather than just noted (migration `x37foresight1`).
- **Alternative futures matrix** (*Foresight* tab): two key uncertainties, each with a low and a high end,
  make four named futures with narratives and signposts. Analysts plot where things stand as evidence
  arrives (a reason is required); every position is kept and drawn as a trajectory across the 2×2, with
  the current future highlighted, a hover note per point, a table view, and a warning when the latest
  move crosses into another future.
- **Bayesian evidence ledger** (a key judgment's *Evidence ledger*): weigh each piece of evidence by how likely
  it would be if the judgment were true and if it were false. Starting from the first estimate, the ledger
  shows the probability the evidence implies, step by step on a chart and in a table, in plain words
  ("6.0× more likely if true"). Evidence about as likely either way is marked non-diagnostic, the most
  diagnostic item is highlighted, and a gap of 15 points or more between the stated estimate and the
  implied one is flagged (migration `y38bayeschain1`).
- **Reporting chains and circular reporting** (*Evidence* tab): record that a report repeats, cites or shares
  an origin with another. The case shows how many independent origins stand behind its reports, groups
  reports that trace to one origin (including origins not on the case), flags loops of reports citing each
  other, and catches items graded "confirmed by other sources" that nothing independent confirms. The
  deception check's hints now draw on these chains.
- **Argument map** (*Analysis* tab): lay out each claim with the reasons for it, the objections against it,
  rebuttals of those objections and the evidence (with its grade) under each. An objection stands until it
  is rebutted, and what it attacks falls while it stands (shown struck through). Each claim gets a verdict
  (supported, contested, challenged, unsupported); unanswered objections and reasons resting on nothing are
  flagged (migration `z39argmap1`).
- **Pattern of life** (*Chronology* tab and *Actor Index*): chronology entries on a day-of-week by hour-of-day
  grid in the viewer's local time, for the case, one actor on it, or one actor across every case you can
  open. Shows the busiest slot, the longest quiet stretch, and the entries at hours that are otherwise rare,
  with a table view of every cell.
- **Key judgments with analyst calibration:** on a case's *Analysis* tab, state what you judge to be true or
  about to happen with a probability (shown live in ICD 203 words), a confidence level and a date the answer
  should be known. Revise the estimate as evidence arrives (every revision is kept), then record whether it
  happened. The *Calibration* page scores resolved judgments: Brier score, skill against the base rate,
  over/underconfidence in points, a reliability diagram (with a table view), Brier by stated confidence and
  by analyst, and the judgments whose outcome is now due (migration `u34tradecr1`).
- **Case chronology** (*Chronology* tab): what happened when (a moment or a "sometime between" window), how
  sure we are (confirmed, reported, inferred), who was involved, where, and the evidence it rests on. The
  platform finds the same actor in two places at overlapping times (a *contradiction* when both are
  confirmed, otherwise a *tension*), the three longest unexplained gaps and inferences with no evidence. The
  briefing now includes the chronology and the open key judgments.
- **Collection plan** (*Collection Plan*): for each open requirement, the collection tasks by source type
  (human, signals, imagery, open source, sensor, records, partner, other) with assignee, due date, status and
  what came back; a requirements × sources matrix flags requirements nobody is collecting against and
  overdue tasks, and each requirement card shows its collection.
- **Indicators & warnings board** (*Indicators & Warnings*): name a threat you want early warning of and list
  what you would expect to see first, each weighted minor / significant / critical. Move an indicator
  between *not observed*, *possible*, *observed* and *confirmed* with a note; the problem's level (low,
  elevated, high, critical) is the weighted share seen ("possible" counts half), a confirmed critical
  indicator means at least high, and the 7-day trend is rebuilt from the change log. Indicators can point
  at the case that tracks them (migration `t33warnpir1`).
- **Intelligence requirements** (*Requirements*): the questions that matter (PIR-1, PIR-2 …) with a
  priority, an owner, a latest-time-of-intelligence-value date (flagged once passed) and an answer, linked
  to the cases working on them. The summary shows open, overdue, uncovered and answered requirements;
  each case's *Overview* lists the requirements it serves.
- **Case briefing with redaction** (*Briefing* tab): a one-page brief built from the case (bottom line,
  context, hypotheses, assumptions, decisions, challenges, graded evidence, tasks, requirements, handover).
  Choose what to black out (people's names, e-mail addresses, phone numbers, coordinates, record ids and
  your own terms), preview the bars, then download Markdown. Downloads are audited
  (`investigation.briefing_export`) with the counts only, never the text.
- **Compare cases** (*Compare Cases*, or tick 2–3 on the list): side by side health, status, owner, tags,
  evidence and its grades, hypotheses, requirements and people, with everything the cases share pulled to
  the top and highlighted.
- **Admiralty source grading of evidence:** grade the source's reliability (A–F) and the information's
  credibility (1–6) separately on any evidence item; the grade ("B2") shows in the evidence list and in
  ACH rows (`GET/PUT /evidence/{id}/grade`, `evidence:manage`; audited `evidence.graded` with before/after).
- **Pinned notes:** pin up to five key notes to the top of a case; they also appear on its *Overview*
  (`PUT/DELETE /investigations/{id}/notes/{note_id}/pin`; audited).
- **Task progress in the list:** a *Tasks* column shows "3 of 4 done" with a small bar
  (`GET /investigations/task-progress`).
- **CSV export of the list:** *Export CSV* downloads the investigations matching the current filters and
  sort (up to 5,000), with spreadsheet formula injection neutralised; audited
  (`GET /investigations/export.csv`, `investigation:export`).
- **Calendar:** a month view of when open cases and their open tasks are due, with *Only my cases and
  tasks*; an agenda list on small screens (`/calendar`, `GET /investigations/calendar`).
- **My Work:** *Mark done* on each of your tasks, and *Recently viewed* cases (kept in this browser only and
  cleared on sign-out).
- **Investigation due dates:** an optional target date, set when creating a case or on its *Overview*
  (`due_date` on create and `PATCH`; `null` clears it; audited). Shown in words ("Overdue by 3 days",
  "Due in 2 days") in the list, the case and *My Work*; the list sorts by *Due soonest*; *My Work* and the
  dashboard banner count overdue assigned cases (`overdue_total`). A closed case is never overdue.
- **Notification settings** (foot of the Notifications page, `GET/PUT /notifications/preferences`):
  turn off background investigation updates (notes in followed cases, status changes, being added
  to a case). Mentions, questions, assignments, review requests and security notices always arrive.
- **My Work** page (*Investigations & fusion → My Work*, `GET /investigations/my-work`): open review
  questions assigned to you, investigations waiting for your review and investigations assigned to you
  that are still in progress, most urgent first, each linking straight to the case. The Overview
  shows a one-line *Waiting for you* summary when anything is.
- **Fixed:** editing a note lost keyboard focus after every character typed (the note card was
  re-created on each keystroke).
- **Supersede an assessment:** a published or archived assessment can be replaced with a new
  draft copied from it (content and evidence links) from its page or `POST
  /assessments/{id}/supersede`, with a required reason. The old one keeps its published judgment,
  records the reason in its version history, links to the replacement and accepts status
  changes only. Either page can show what the written judgment changed between the two. The status buttons now show only the moves the server allows, with plain labels
  (*Send for review*, *Publish*, *Archive*), and the version history shows what changed in each
  version (field by field, before and after, newest first) instead of raw JSON snapshots, which
  stay available per version. No migration.
- **Passkeys and security keys (WebAuthn)** as a second factor: with two-factor on, *My Account* adds,
  renames and removes up to 10 (password required); the sign-in code step then offers "Use a passkey"
  first, and the code still works. Verified with `py_webauthn` (origin and relying-party checks,
  single-use five-minute challenges, clone detection by signature counter); public keys only are
  stored; adding or removing one is audited and notified; turning two-factor off removes them.
  New settings `WEBAUTHN_RP_ID` (required in production to add passkeys) and `WEBAUTHN_ORIGINS`;
  new dependency `webauthn` (BSD-3). Passwordless sign-in is not offered.
- **Signed audit checkpoints:** `POST /audit/checkpoint` signs the audit chain head with Ed25519, and
  `POST /audit/checkpoint/verify` (or `scripts/verify_audit_checkpoint.py`, offline) checks a saved
  checkpoint. This detects a wholesale rewrite of history that recomputes every hash, which the chain
  check alone cannot. New optional setting `AUDIT_SIGNING_KEY`.
- **Idle sign-out:** after `SESSION_IDLE_TIMEOUT_MINUTES` (default 30) without input in any tab, a
  "Still there?" dialog counts down 60 seconds, then signs out (WCAG 2.2.1: the warning can be extended).
  Tabs share activity, so working in one keeps the others alive. Enforced in the browser; `0` disables it.
- **Light theme:** a sun/moon button in the header (and on the sign-in page) switches between the dark
  and a light theme, remembered per device. Every text colour was checked at >= 4.5:1 on every light
  surface and chart marks at >= 3:1; the axe audit runs in both themes.
- **Keyboard shortcuts dialog:** Ctrl+/ (Cmd+/) lists the shortcuts. Only modifier shortcuts are used,
  so speech-input users never trigger one by accident (WCAG 2.1.4).
- **Command palette:** Ctrl+K / Cmd+K (or *Search* in the header) jumps to any page you can open,
  with fuzzy matching and full keyboard support. From two characters it also searches records
  (investigations, events, assessments, evidence, sensors, sources, assets, media, scenarios, models)
  through the new `GET /search/quick`, which applies each type's read permission and visibility rules.
- **Overview charts:** events observed per day over the last 14 days (hover or arrow keys for each day,
  table view) and the priority mix, from new aggregates on `GET /dashboard/summary`
  (`events_by_day`, `events_by_priority`, `window_days`).
- **New sign-in page:** what the platform is and does, next to the sign-in form; the demo entry comes
  first on phones. Optional `VITE_SOURCE_URL` link (set by the demo image).
- **Accessibility:** every page now passes axe-core WCAG 2.2 A/AA checks with no serious or moderate
  violations at desktop and phone widths (was 0 of 77 pages): colour contrast (palette retuned: solid
  buttons on `accent-600`, muted text `#8590a3`, danger buttons `red-600`), labelled selects, 24 px
  targets, keyboard-scrollable tables and code blocks, underlined inline links, valid description lists,
  a skip link, and real modal dialogs (labelled, focus moved in and restored, Tab kept inside, Escape
  closes). `backend/scripts/e2e_a11y.py` repeats the audit in a browser; a Vitest axe check guards the
  sign-in page.
- **Tamper-evident audit log:** every audit row is linked into a per-organization SHA-256 hash chain.
  `GET /audit/integrity`, *Audit Explorer → Verify integrity* and `scripts/verify_audit_chain.py`
  (`--json`, `--expect` against saved heads) report the first edited, deleted, inserted or moved row.

### Changed
- Frontend toolchain: Vite 8 (Rolldown), `@vitejs/plugin-react` 6, Vitest 5, ESLint 10 with
  `eslint-plugin-react-hooks` 7 (React Compiler rules; `set-state-in-effect` is off, with the reason in
  `eslint.config.js`), TypeScript 6.0, jsdom 31, React 19.3, Tailwind 4.3.5. Node 20.19+/22.12+ required.
- Backend: FastAPI 0.168, SQLAlchemy 2.1.10, Pydantic 2.14, uvicorn 0.56, Alembic 1.20.1, psycopg2 2.9.13,
  bcrypt 5.1, PyJWT 2.15.1, NumPy 2.5.5, pytest 9.2, httpx 0.29 (supersedes Dependabot PRs #17-#25).
- Images: Node 24 LTS, Python 3.13 on Debian 13 (trixie), nginx 1.30 (stable); CI uses Node 24.
  Dependabot now watches all three Dockerfiles and skips non-LTS Node and mainline nginx releases.

### Fixed
- `react-router` 7.18.4 had two **high**-severity advisories (GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj)
  that would fail CI's audit step on the next push; now 7.18.7. `cross-spawn` (dev, critical) updated.
- Backup/restore tests started failing on 2026-12-02: their report window began on a fixed date and
  grew past the 366-day maximum. The window is now relative to today.
- Logout never reached the server's cookie handling (the session-mode header was missing).
- `docs/security/AUTHENTICATION_AND_AUTHORIZATION.md` still described localStorage tokens and no key
  rotation grace; `docs/api/API_REFERENCE.md` claimed `GET /audit` returns system rows (it never does).

- Dark theme: the critical red (`#ef4444`) measured 4.48:1 as text on a card and 4.08:1 inside the red
  error boxes, below WCAG AA. It is now `#f87171` (>= 4.7:1 on every dark surface, tinted or not).
- Four labels used colour classes that do not exist (`text-status-danger`, `text-status-success`) and so had
  no status colour: the investigation *Remove* and *Unlink* buttons, mismatched evidence checks and verified Copilot
  citations. They now use the critical and good tokens.

- Page headers stack on phone-width screens: action buttons used to squeeze the page title into a
  narrow column (the Event Explorer title wrapped over three lines at 390 px).

### Changed (earlier, unreleased)
- Public demo access: *Explore the live demo* (`POST /api/v1/demo/session`) opens a guest analyst session with no
  password; `GET /api/v1/demo` no longer returns accounts or a password, and the sign-in page no longer offers
  one-click sign-in as every role. `scripts/secure_demo_accounts.py` gives every seeded account a random password
  before the demo is announced ready and creates the owner's administrator from `AEGIS_ADMIN_USERNAME` /
  `AEGIS_ADMIN_PASSWORD`.

## [1.0.0-rc.3] -- 2026-10-19

Public-showcase release. Not yet tagged or pushed. No database migration (head `c16r3p0rt01`).

### Added
- **One-container public demo** (root `Dockerfile`): frontend served by the API process, real
  detector weights and the COCO sample baked in, `scripts/demo_server.py` resets and reloads synthetic
  demo data on every start and every `DEMO_RESET_HOURS`, then runs the real detector on three CC BY
  photos and the real-photo evaluation. Runs free on Hugging Face Spaces (`scripts/export_hf_space.py`,
  `deploy/huggingface/`) or Render (`render.yaml`); guide in `docs/operations/PUBLIC_DEMO.md`.
- `DEMO_MODE`: one-click demo sign-in (`GET /api/v1/demo`); shared demo accounts cannot be locked out
  or have their password, role, status or sessions changed.
- `FRONTEND_DIST_DIR`, `FRONTEND_CSP_FILE`, `FRONTEND_FRAME_ANCESTORS`: serve the built frontend with
  the same CSP and caching rules as the nginx image.
- Inference job page draws the detections on the analysed image and names the model.
- CI job `demo-image` builds and checks the demo container; Dependabot; issue and PR templates.
- README rewritten for showcasing, with new screenshots and an architecture diagram.

### Fixed
- `TRUST_FORWARDED_HEADERS` was documented but never used: behind a proxy every visitor shared one
  rate-limit bucket. The client address is now read from `X-Forwarded-For`, `TRUSTED_PROXY_HOPS`
  entries from the right (client-supplied entries are ignored).
- The sign-in page showed the development password in every build; it now appears only in demo mode
  (from the server) or in the development server.
- Model Evaluation listed synthetic runs' mAP as "undefined" (not computed): now "--".
- `scripts/verify_release.py` reported a false secret-scan failure on Windows once the repository passed
  ~840 files (command line too long); the scan now runs in batches.

### Changed
- Internal working notes removed from the repository.

## [1.0.0-rc.2] -- 2026-10-19

Not yet tagged or pushed (local branch `release/final-stabilization`). No database migration: the
schema head is still `c16r3p0rt01`; the timestamp column type change is Python-side only.
**Upgrade notes:** run `alembic upgrade head` as usual; browsers sign in again once (sessions move to
an HttpOnly cookie); optionally run `scripts/fetch_models.py` and `scripts/fetch_eval_data.py`.

### Added
- **Real pretrained object detector**: SSD-MobileNet v1 COCO via OpenCV DNN (person, vehicle), weights
  downloaded by `scripts/fetch_models.py` and verified against pinned SHA-256s before every load.
- **Real-image evaluation**: `scripts/fetch_eval_data.py` (deterministic COCO val2017 sample) and
  `app/cv/coco_eval.py` (per-class AP@0.5, P/R/F1, mean IoU through production post-processing),
  available in the evaluation API, MLOps experiments and the Model Evaluation page. Measured: SSD
  mAP@0.5 0.461 vs HOG 0.003 on 200 photos.
- Browser sessions with the refresh token in an HttpOnly, SameSite=Strict cookie; access token in
  memory only; `/auth/logout`; `SECRET_KEY_PREVIOUS` rotation grace period.
- `scripts/sweep_orphan_files.py`; persistent `aegis_models` Docker volume.
- MIT `LICENSE`.

### Fixed
- Timestamps on SQLite were returned without an offset (UI showed shifted times outside UTC) and
  aware non-UTC values were stored as wall time: new `UTCDateTime` column type everywhere.
- `GET /events` returned 500 when one stored row had an out-of-range coordinate.
- Spatial-relationship runs silently analysed only the earliest records (and a query LIMIT hid it).
- Sensor detail kept the previous sensor's measurement type across navigation.
- Session refresh shared the 10/min login limit (a few reloads signed users out); a failed refresh
  left its request open.

### Changed
- Map uses plain Leaflet (react-leaflet, Hippocratic License 2.1, removed).
- Tailwind CSS 3 -> 4: `npm audit` 0 vulnerabilities (was 5 high + 2 moderate, dev-only).
- 13 duplicated UTC helpers replaced by one; ~90 unused imports removed; frontend lint 0 warnings.
- One shared rate limiter; `RATE_LIMIT_REFRESH` for session refresh.

### Also in this release (consolidation pass, 2026-10-18)
#### Fixed
- **Analytics on non-UTC PostgreSQL servers** labelled time buckets in the server's local zone and
  silently dropped late events from bucketed series (`to_char()` follows the session `TimeZone`).
  Buckets are now computed in UTC; regression tests run on both engines. Found by running the full
  suite on a real PostgreSQL 16 configured with the OS time zone.
- The full backend suite now passes on PostgreSQL: 26 fixtures that referenced non-existent users/assets
  now create real rows; 2 tests that assumed naive datetimes now convert correctly.
- Model/dataset versions were shown as "vv1"; a shared `formatVersion` helper is used instead.
- Vitest 3.2.7 (briefly added in this pass) carried 2 critical dev-only advisories; pinned Vitest 4.1.11 instead.

#### Added
- Content-Security-Policy for the frontend container (`script-src 'self'`, no inline script), defined
  once in `nginx.conf`, rendered at image build time with the map tile origin, served identically by
  `npm run preview`, and browser-verified (0 violations; injected inline script blocked).
- Route-level code splitting: main bundle 930 kB -> 337 kB.
- Frontend tests (Vitest + Testing Library, 49 tests) and `npm test`.
- `scripts/verify_release.py`: repeatable local release checks reporting PASS / FAIL / NOT RUN / BLOCKED.
- `detect-secrets` baseline and CI secret scan.
- CI: runs on `release/**` branches and on demand; Python 3.12/3.13/3.14 matrix; full PostgreSQL suite
  in a non-UTC session; frontend tests; container CSP-header and restart-persistence checks.
- `SECURITY.md`; real screenshots in `docs/images/`.

#### Changed
- `AdminOnly` moved to its own component (no behaviour change).
- README restructured (scope disclaimer; implemented vs simulated vs planned; evidence-based
  requirements; release status).

## [1.0.0-rc.1] -- 2026-10-18

First release candidate, after a final stabilization pass verified on a clean Windows 11
machine. Migration head: `c16r3p0rt01` (no new migration in this release).

### Fixed
- `scripts/seed.py` created tables with `Base.metadata.create_all()`, so seeding a database that
  was behind the migration head made the next `alembic upgrade head` fail with "table already
  exists". It now refuses unless the database is at head.
- Python 3.14: `psycopg2-binary` 2.9.10 has no wheel and failed to build; pinned 2.9.11.
- ORM and migrations disagreed on `model_records` (unique `(name, version)` index, nullable
  `framework_metadata`); `alembic check` is now clean and `check_schema_drift.py` is strict.
- `gen_config_reference.py --check` (and its test) failed on Python 3.14 because `Optional[...]`
  is reported as `Union`.
- Rate-limited requests returned `{"error": ...}`, which the UI could not display; 429s now use
  the standard `{detail, request_id}` shape with `Retry-After`.
- Event detail requested a raw record for every event and showed a wrong explanation when none
  existed; the job detail page requested raw records for viewers (always 403).
- Model output detail listed a record twice (duplicate React key).
- CI: the PostgreSQL job passed `-n0` without `pytest-xdist` installed.
- Data-origin badge called uploaded and connector records "real upload"; labels now describe how
  a record entered ("file upload", "external source", "synthetic demo").

### Changed
- Navigation: grouped, collapsible sidebar from a single `navigation.ts`, with a slide-in menu on
  phones; the Overview page lists workspaces instead of a stale build note.
- Administrator-only pages show an explicit notice to other roles (the server already refused
  their requests).
- `react-router-dom` 6.28 → 7.18.4 (clears the two moderate runtime advisories).
- Documented support: Python 3.12+ (3.11 cannot install the pinned NumPy), Node.js 20+.
- `AEGIS_DEV_API_TARGET` points the Vite dev/preview proxy at another backend.
- README rewritten for new readers.

### Added
- `scripts/demo_walkthrough.py`: an 11-step demo across all major modules through the public API.
- `scripts/e2e_route_walk.py`: browser walk over every route, per role and viewport.
- `docs/guides/LOCAL_DEVELOPMENT.md`, `CONTRIBUTING.md`, this changelog.
- Tests: seed/migration regression, rate-limit error shape, navigation-completeness contract.
