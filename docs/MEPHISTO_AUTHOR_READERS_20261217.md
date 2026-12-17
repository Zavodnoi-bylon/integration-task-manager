# Mephisto author-scoped ticket readers — 17 December 2026

The owner approved production access for the designated team lead to all tickets
created by the Mephisto user account, including Destination. Ticket authors and
all existing user/workflow permissions must be preserved.

## Production verified — 17 December 2026, 17:32 Moscow

Owner explicitly approved this production change. Applied14:31:41UTC and
verified14:32:38UTC. Code6df9001; Mephisto image2877b646285d healthy,restarts0.
Exactly3source/static files match the tested candidate. Other19containers,
environment, every existing membership/team link and original ticket authors
were checked unchanged. Migration0025 and one approved reader/author grant
were applied; no ticket, comment, draft, role or allowlist was rewritten.

Forced-read-only checks in the running package confirm that Nelli's team queue
contains all9existing Mephisto-account tickets, including Destination#323 and
#237. Every card retains the original author and public conversation only;
new messaging/workflow actions are absent. Own-task scope remains unchanged.
Another supervisor and two buyers receive no new visibility; anonymous API401.
The real HTTPS page and all4versioned assets return200 with matching hashes.
No persisted test sessions, Telegram/model calls or production test tickets.

227Python/126Node and15PostgreSQL integration tests passed, including6new access,
6existing buyer and3search cases. Three new JS cases also passed against the
actual patched production asset. Schema-only restore/migration/idempotence and
runtime SELECT-only grant checks passed; production user rows copied0.
Fresh dependency audit22entries/0known vulnerabilities.

User navigation: reopen Mephisto Mini App → Задачи → Вся очередь. New tickets
created by that same account are included automatically by author. This is read
access; existing own-task and buyer-team decisions remain available as before.

Private APPLIED.json/VERIFIED.json and the pre-release Compose/policy/author
metadata checkpoints are preserved in the change directory below. The additive
schema remains rollback-compatible with the prior image.

## Implementation

- Additive migration0025 creates ticketing.ticket_author_readers. Its rows are
  profile/reader/author-specific; this release permits Mephisto only. Both sides
  reference existing memberships. The application role gets SELECT only.
- A read grant extends the supervisor team list and card read. Every read checks
  grant activity, the reader's live active supervisor membership and the author's
  active membership. No author ID or tenant override is accepted from a browser.
- Existing buyer-team links and mutation gateway remain unchanged. A grant never
  makes the reader the author and does not add messaging/workflow/internal-note/
  deletion/draft-inspection permissions. Existing overlapping buyer-team rights
  keep working. The UI honours the server's can_post_message capability.
- A single privately configured grant targets the owner-approved pair. Real user
  IDs/rosters are operational data and are not embedded in code or this document.
  No other supervisor automatically receives the new visibility.
- Existing and future tickets, both types and all statuses, are selected by
  author. The reader uses Задачи → Вся очередь; Мои remains their own tickets.

## Verification and candidate

Checkpoint bf18aac; all126Node tests pass, including3new read-only composer/UI
cases. Six PostgreSQL access tests cover old/new tickets, types, search/paging,
authorship, public-only conversation, forbidden mutations, revocation, unrelated
users/profiles, overlapping buyer-team workflow and read-only runtime privileges.
Existing buyer/search integration suites and full Python unit suite pass in the
actual candidate. Syntax/name lint passes;22dependency entries have0known issues.

Migration was restored and applied twice on the actual production ticketing DDL,
in a private isolated PostgreSQL. Only schema and technical migration metadata
were copied; NO production user/ticket/message rows were exported. An earlier
attempt at a full production-data restore was blocked by automatic review and
was replaced with this safer schema-only check. Mutation tests use a second,
entirely synthetic database. No model/Telegram calls or production test tickets.

Candidate2877b646285d derives from live Mephisto437d9b5ea0ee. Exactly3installed
files differ: canonical.py, dto.py and web/assets/app.js. Dependencies and runtime
settings are unchanged; Kalisto and the stopped test bot are outside rollout.
The private APPLIED/VERIFIED receipts confirm this release is deployed.

## Source and operations map

- services/task-miniapp/migrations/0025_author_ticket_readers.sql.
- services/task-miniapp/src/dest_miniapp/canonical.py: actor-scoped list/card read
  and separation of read-only access from buyer-team workflow.
- services/task-miniapp/src/dest_miniapp/dto.py: explicit composer capability.
- services/task-miniapp/src/dest_miniapp/web/assets/app.js: composer capability.
- services/task-miniapp/tests/integration/test_author_readers_pg.py and
  services/task-miniapp/tests/author_reader.test.cjs.
- Private build/tests/schema-only restore:
  /opt/team-activity-prod/build/nelli-mephisto-visibility-20261217/.
- Private rollout checkpoint/rollback:
  /opt/team-activity-prod/changes/nelli-mephisto-visibility-20261217/.

Roll out migration0025 before the candidate image, then activate only the approved
read grant. Verify real cards/queue/author and unrelated-user isolation using
forced-read-only queries. Preserve memberships, team links, ticket records,
environment and all19othercontainers. No Telegram workers need a restart.

Rollback only this image and deactivate/delete the one newly added grant. Leave
the additive empty table/migration in place; old code ignores it. Never restore
stale task data, reset roles or widen buyer-team links as a workaround.
