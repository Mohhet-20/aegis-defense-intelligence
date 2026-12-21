# Watchlists and notifications

How an analyst finds events, saves a search, and is told when new events match it.

## Searching events

*Event Explorer* (`/events`) filters on:

| Filter | Rule |
|---|---|
| Keywords | Every word must appear in the title or the description, case-insensitive. `%` and `_` are ordinary characters. At most 8 words. |
| Priority | One triage priority. |
| Source | One registered data source. |
| Event type | Exact event type, for example `perimeter_motion`. |
| Data origin | `user_upload`, `external_source` or `synthetic_demo`. |

The filters live in the page address (`/events?q=north+gate&priority=high`). A search can therefore be
bookmarked or sent to a colleague (who still sees only their own organization's events), and the back button
returns to the previous search. The analytics dashboards' drill-down links use the same parameters.
*Export CSV* (administrators and analysts) exports exactly what the filters select, and the audit record
lists the filters.

## Saving a search as a watchlist

With at least one keyword, priority, source or event type set, *Watch this search* opens a new watchlist
already filled in from the filters. Change anything before saving. The data-origin filter is not part of a
watchlist. Watchlists can also be created from scratch under *Watchlists*.

Watchlist conditions all have to hold, and an empty one is ignored. Priority and event type each accept
several values (any of them). Keywords follow the same rule as the search box, using the same code, so a
watchlist made from a search matches what that search showed.

Each watchlist page shows what it would have matched over the last 30 days, so you can check the conditions
before relying on them.

## When notifications are raised

Matching runs once each ingestion job finishes, for file uploads and connector runs alike (every event in
AEGIS arrives through one of the two). Only events that job accepted are considered, so old events never
trigger anything.

- One to three matching events from a job: one notification each, linking to the event.
- More than three: a single digest ("Gate watch: 12 new matching events"), linking to the watchlist.

The header bell shows the unread count (refreshed every minute while the tab is visible). *Notifications*
(`/notifications`) lists them, can show only unread ones, and has *Mark all as read*. Opening a notification
marks it read.

## Account-security notices

The same bell and list also carry notices about your own account, tagged *Account security* and linking to
*My Account*: a sign-in from a browser and operating system the account has not used recently, a sign-in
with a recovery code, a password change or administrator reset, two-factor sign-in turned off, an
administrator signing you out, and a session ended because its sign-in token was used twice. What triggers
each one, and the limits, are in `docs/security/AUTHENTICATION_AND_AUTHORIZATION.md`.

## Investigation notices

Tagged *Investigation*, these tell you about work aimed at you (`collaboration_notice_service.py`):

| Notice | Raised when | Opens |
|---|---|---|
| *X mentioned you in "case"* | someone writes `@yourusername` in a note of an investigation, or adds that mention when editing a note (mentions the note already had do not notify again) | the investigation's *Notes & review* tab |
| *X asked you a review question* | a review question is created for you, or reassigned to you | the *Notes & review* tab |
| *X assigned you "case"* | an investigation is created with you as assignee, or its assignee changes to you | the investigation |
| *X added you to "case"* | you are added as a member (a later role change is not a new notice) | the investigation |
| *X gave you a task in "case"* | a task in the case is created for you or reassigned to you; the text is the task and its due date | the investigation |
| *X added a note to "case"* | you **follow** the case (the *Follow* button on the investigation page) and someone else adds a note; skipped if that note already mentioned you or asked you a question | the *Notes & review* tab |
| *X sent "case" for your review* | the case moves to *pending review* and you are one of its `reviewer` members; the reason given, if any, is the text | the investigation |
| *X closed / archived / reopened "case"* | the case is closed, archived or reopened (through the workspace buttons or an edit), and you are its assignee, a member or a follower (followers also hear when it is sent for review); the closure reason is the text | the investigation |

Who is told: only people who can open the investigation, meaning active users of the same organization
whose role can read investigations and who pass its restriction (for a restricted case: administrators,
the assignee and members). Routine moves (open ⇄ active, back from review) raise nothing. Anyone else is skipped without a trace, so a mention cannot reveal a
restricted case or its text to someone outside it. Nobody is told about their own action, at most 20
people are notified per note, and the shared public-demo accounts get none. Mention names are matched
case-insensitively; an address such as `ops@example.org` is not a mention, and a trailing full stop is
punctuation. While typing `@` in a note, the page suggests the people who can open the case
(`GET /investigations/{id}/mentionable`), and saved notes highlight mentions of them.

### Turning notices off

*Notification settings*, at the foot of the Notifications page (`GET/PUT /notifications/preferences`),
lets each person turn off the background updates: new notes in followed cases, status changes, and
being added to a case. A muted notice is never written (turning it back on does not bring back what
was skipped). Mentions, questions put to you, assignments, review requests and account-security
notices cannot be turned off: they are addressed to you, and missing one would leave work or a warning
unseen. A watchlist's matches stop when the watchlist is paused.

## Privacy and access

- A watchlist and its notifications belong to one person. Nobody else can see them, administrators
  included; another user's watchlist id answers `404`.
- At match time the owner's access is checked again. Someone who has been deactivated, moved to another
  organization or no longer has `event:read` gets no notifications.
- Notifications carry an event's title and type, which the owner could read anyway.

## Limits

| Limit | Value |
|---|---|
| Watchlists per person | 25 |
| Keywords per watchlist or search | 8 |
| Notifications kept per person | the newest 500 (older ones are deleted) |
| Watchlist preview | last 30 days, newest 20 shown |

## What this does not do

- Nothing is sent outside the application: no e-mail, SMS, webhook or push.
- No notice when a mention is removed, a member is removed or an investigation is unassigned.
- No real-time push. The bell polls every 60 seconds.
- Events that already exist when a watchlist is created do not raise notifications (use the preview).
- No sharing of watchlists between people, and no organization-wide alert rules.

## API and tests

Endpoints: see *Watchlists and notifications* in `docs/api/API_REFERENCE.md`. Tests:
`backend/tests/test_watchlists.py`, `backend/tests/test_event_search.py`,
`frontend/src/pages/EventsPage.test.tsx`, `frontend/src/components/notifications/NotificationBell.test.tsx`,
`frontend/src/components/watchlists/WatchlistForm.test.tsx`; investigation notices:
`backend/tests/test_collaboration_notices.py`, `frontend/src/components/investigations/NotesTab.test.tsx`,
`frontend/src/components/investigations/mentions.test.ts`, `frontend/src/components/investigations/FollowButton.test.tsx`;
settings: `backend/tests/test_notification_preferences.py`,
`frontend/src/components/notifications/NotificationSettings.test.tsx`.
