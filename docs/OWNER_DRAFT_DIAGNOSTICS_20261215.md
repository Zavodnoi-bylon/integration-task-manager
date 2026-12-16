> Deployed and verified16December13:08Moscow, code50b68f7.
> [Current production receipt/rollback](OWNER_DIAGNOSTICS_PRODUCTION_20261216.md).
> Earlier prepared/approval notes below are historical.

> 16December: this pending release now also includes the GEO confirmation guard.
> Use the updated [MULTIGEO_GUARD_20261216](MULTIGEO_GUARD_20261216.md) candidates/helper;
> the15December candidate is superseded. Production is still not deployed.

# Owner draft diagnostics and rate omission warning

Owner request, 15 December 2026. Checkpoint `cb35e7b`; no Git push requested.

Only active Telegram ID `8989453853` receives `capabilities.inspect_drafts`.
Both Mini Apps expose **Создать → Все черновики**. The separate read-only dialog
lists both profiles, with author/Telegram ID, bot, draft ID, state, public ticket
number and pagination. Filters: bot, draft/submitted, author name, Telegram ID,
draft number or public ticket number. Opening shows saved fields/options, edited
offer and original forwarded evidence. Foreign save/submit/delete APIs retain their
existing author/profile restrictions. No impersonation or ownership changes.

Owner-only routes, checked both in API and gateway:

- `GET /api/owner/drafts`
- `GET /api/owner/drafts/{draft_id}`
- `GET /api/tickets/{ticket_id}/creation-settings`

The ticket card shows **Настройки при создании** for this same owner. New tickets
atomically store an allowlisted immutable `metadata.creation_settings` JSONB
snapshot alongside the ticket insert: selected advertiser, new-advertiser flag,
CAP/mode, manual comment, structured TA fields or Mephisto source/approach and
manual/default flags, no-rate/multigeo, saved form choices/landing rows. The saved
advertiser label accompanies its catalog key in future forms. No offer body is
duplicated into metadata. Historical tickets use the linked submitted draft;
when absent, only actually preserved metadata is shown with a partial-history
notice. No backfill, schema migration or modification of previous tickets.

For Mephisto, `no_rate=true` plus explicit money/rate in the offer yields
`422 rate_confirmation_required` before draft save/model calls/ticket creation.
URLs are excluded from detection; CAP alone is not a rate. The client displays
the matched values and offers **Добавить ставку**, **Создать без ставки** or
**Назад**. Include clears no-rate in payload and saved form; omission requires
strict `rate_omission_confirmed=true`. Confirmation is per submission, not a
permanent bypass; the UI records it in the submitted form snapshot. New and
restored draft flows both use this guard. Normal rate extraction is unchanged.

Files: `creation_diagnostics.py`, `api.py`, `canonical.py`, `dto.py`, `gateway.py`,
`permissions.py`, `postgres_uow.py`, `web/index.html`, `web/assets/app.js`,
`web/assets/creation-diagnostics.js`, `web/assets/styles.css`.

Verification before rollout: 221 local Mini App Python tests, 106 Node tests,
Ruff E9/F and diff checks. Each actual profile candidate was tested against an
isolated internal-network tmpfs PostgreSQL, using full current migrations and
synthetic data: global owner reads, author/profile write restrictions, revoked
owner/other-admin denial, search injection, paging, native destination creation,
snapshot persistence, submitted history and cross-profile ticket denial. New
unit/API checks: Kalisto 5 owner/data checks, Mephisto 6 including confirmed rate
omission. No real offer was replayed, no production test ticket was created.

Production candidates preserve each deployed profile's existing implementation;
only the above 11 files change per image. In particular, existing Mephisto direct
draft submission is retained; Kalisto keeps its existing result recovery. No env,
workers, bots, advertiser sync, Explorer, PostgreSQL or test stack changes.

Private build/tests: `/opt/team-activity-prod/build/owner-diagnostics-20261215/`.
Planned checkpoint/receipt: `/opt/team-activity-prod/changes/owner-diagnostics-20261215/`.
Production state must be confirmed in APPLIED/VERIFIED receipts; a built candidate
alone does not prove deployment. Rollback changes only the two web images using
the current Compose, preserving all other configuration and database data.

## Prepared rollout, not deployed — 15 December 17:21 Moscow

Implementation `cdcc8f0`; 221 Python/106 Node tests pass. Fresh audits:22 packages
each,0 vulnerabilities. Real READ ONLY candidate checks in both profiles returned
Mephisto#309 with its saved no-rate/multigeo flags, denied other users, preserved
normal cross-profile ticket restrictions. No writes/model calls/test tickets.
Kalisto candidate8ac48b02ffdc; Mephisto candidate949a14d25665.

Automatic tool approval rejected the production switch because it requires explicit
permission to deploy and restart both Mini Apps. The command did not execute.
Current production images remain2daa1d7e70e9/3cab37a6626b. Obtain owner confirmation
before applying the concrete two-service rollout.
