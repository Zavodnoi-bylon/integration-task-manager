# Mephisto draft version reconciliation — 17 December 2026

## Production verified — 17 December 2026, 11:39 Moscow

Applied at 08:39:08 UTC and verified at 08:39:55 UTC. Code `afb0f66`;
Mephisto image `437d9b5ea0ee`, healthy, zero restarts. All five installed source
hashes match the tested candidate. All other 19 containers, including Kalisto,
retain their previous IDs/images/start times/states/restart counts. Environment
unchanged. Test stack remains stopped.

Public Mephisto page and all four versioned assets return 200 and match their
content hashes; anonymous form recovery returns 401. The actual running package
passed forced-read-only author recovery 200 / foreign-owner recovery 404 /
separate global owner diagnostics 200. Live draft was version 20, read without
modification (the earlier candidate check observed version 19). No manual draft
reset, test ticket, migration, Telegram request or model replay was performed.

`APPLIED.json` and `VERIFIED.json` are saved in the private change directory
listed below. Reopen the Mini App to load the updated assets; restoring a local
copy now verifies its baseline instead of always announcing another-device edit.
The separate link-validation rejection is still enforced.

## Observed incident

A failed destination submission preserved the author's form and advanced the
draft version. The following autosave received a version conflict. The UI called
this an edit on another device without verifying the server's current contents.
Opening any saved local copy also unconditionally displayed a conflict.

The safe production timeline establishes a link-validation rejection, server
preservation and a later autosave conflict. It does not establish the browser's
exact event ordering or any other person's edit. The owner diagnostic GET uses
SELECT only; a forced-read-only probe confirmed its separate access policy.

## Targeted correction

- Record the submitted form as an additional known autosave baseline.
- Read the current actor-owned form before recovering a blocked save. A newer
  version is accepted only when its content equals the last saved, submitted or
  in-flight form. Preserve newer local typing and retry once using the confirmed
  version; subsequent races remain blocked by the existing compare-and-swap.
- Reconcile a restored local copy before showing a conflict. Do not reconcile an
  unavailable/submitted draft or a different populated field, flag or landing.
- Use neutral conflict wording: a version mismatch alone does not prove an edit
  on another device. No blind version reset or forced overwrite is introduced.
- The actual older Mephisto image also receives the existing canonical actor-bound
  form-recovery GET, DTO and gateway method. This does not grant owner write
  access to another author's form. No schema migration is required.

The original link-validation rejection is separate and is not bypassed by this
change. No real offer was replayed to the model, and no task was created by tests.

## Verification and release candidate

Canonical Mini App: 227 Python tests and 123 Node tests pass. New coverage includes
10 reconciliation cases, four actual UI local-open cases and two PostgreSQL
integration cases. The actual patched profile passed 28 targeted Node tests,
the two new PostgreSQL tests, four existing form-draft PostgreSQL tests and
targeted API/version/form-state tests on an isolated synthetic database.

A candidate probe against the real database enforced transaction read-only:
author recovery 200, foreign-owner recovery 404, separate owner diagnostics 200.
Draft version remained 19. No database writes or external model calls were made.
Fresh dependency audit: 22 entries, zero known vulnerabilities among auditable
packages; the local application distribution is not listed on PyPI.

Candidate image `437d9b5ea0ee` derives from live Mephisto `c99d3b2a3402`.
Exactly five installed files differ: `api.py`, `canonical.py`, `dto.py`,
`web/assets/app.js`, `web/assets/form-drafts.js`. Runtime settings and dependencies
are unchanged. Kalisto and the stopped test stack are outside this rollout.

Private build evidence:
`/opt/team-activity-prod/build/mephisto-draft-reconciliation-20261217/`.
Prepared deployment checkpoint/rollback:
`/opt/team-activity-prod/changes/mephisto-draft-reconciliation-20261217/`.
Read APPLIED/VERIFIED receipts before treating this candidate as deployed.

## Source map

- `services/task-miniapp/src/dest_miniapp/web/assets/form-drafts.js`: comparison,
  durable submission baseline and bounded safe reconciliation.
- `services/task-miniapp/src/dest_miniapp/web/assets/app.js`: actor-owned read,
  submission baseline, local restore/resume and neutral conflict text.
- `services/task-miniapp/src/dest_miniapp/api.py`: neutral conflict text.
- `services/task-miniapp/tests/draft_reconciliation.test.cjs` and
  `draft_local_open.test.cjs`: autosave and UI regression coverage.
- `services/task-miniapp/tests/integration/test_draft_reconciliation_pg.py`:
  preservation, stale CAS, recovery isolation and genuine concurrent edits.

Rollback only the Mephisto web image to the privately saved pre-release value;
preserve all current environment and all other services. No database rollback.
