# Mephisto: confirmation before overriding explicit GEO with MULTIGEO

16 December 2026. Extends the prepared owner-diagnostics/rate-warning release;
production deployment is still awaiting explicit owner confirmation.

When Mephisto Destination submission has `mephisto_naming.multigeo=true` and its
offer text contains explicit countries, the backend returns
`422 multigeo_confirmation_required` with bounded `geo_candidates`, before draft
save, model processing or ticket creation. It covers both `/api/tickets` and
`/api/drafts/{id}/submit`.

The dialog displays the detected GEO and offers:

- **Использовать GEO**: clear multigeo in the request and form, then let the usual
  formatter extract GEO from the unchanged offer;
- **Оставить MULTIGEO**: retain the flag with strict per-submission
  `multigeo_confirmed=true`, recorded in the submitted form and immutable creation
  snapshot;
- **Назад**: preserve form contents and stop submission.

Rate and GEO warnings are independent. A submission with both conflicts receives
both dialogs before creation. Repeated identical errors terminate the flow; there
is no unbounded retry. Opening a saved draft does not silently confirm a conflict.

Detection is deliberately heuristic, separate from model extraction: GEO-labelled
codes/lists, naming segments, explicit source/approach offer lines, short brand/GEO
lines and common Russian/English country names. URL contents, currency abbreviations
and ordinary English prose such as `in this offer` are excluded. No country is
inferred from a domain or a currency. Unknown/unrecognised wording is not rewritten.

No new dependencies, schema migration, data backfill, ticket edits, API consumer
changes or worker changes. The existing pending owner-only draft inspection and
creation-settings features remain in the same release candidate.

Files: `creation_diagnostics.py`, `api.py`, `dto.py`, `web/assets/app.js`,
`web/assets/creation-diagnostics.js`, `web/index.html`. Tests:
`test_multigeo_guard.py`, `creation_diagnostics.test.cjs`,
`integration/test_creation_diagnostics_pg.py`.

Checks:227 local Python tests,109 Node tests, Ruff E9/F and JS syntax. Isolated
PostgreSQL checks run on both native profile images; Mephisto additionally runs
6 GEO-specific unit/API cases. Tests cover code/name/list detection, false positives,
Unicode case, both request paths, strict confirmation booleans, independent rate/GEO
decisions, cancel/retry bounds and persisted snapshot flags. External services use
stubs; real-data smoke is forced READ ONLY and synthetic conflicting requests stop
at validation.

Updated full-release candidates and evidence:
`/opt/team-activity-prod/build/owner-diagnostics-multigeo-20261216/`:
`BUILT.json`, `TESTED.json`, `REAL_READONLY_VERIFIED.json`.
These supersede the prepared15December candidates. Working services still run
Kalisto2daa1d7e70e9 and Mephisto3cab37a6626b.

Local release helper in the Explorer checkout:
`.work/multigeo-guard-20261216/run_deploy.py` (only after explicit approval).
It switches only the two web images, with configuration equality/health checks,
private checkpoints and image-only rollback. The earlier15December helper is
retired to prevent deploying a candidate without this GEO guard. No deployment
should be reported until APPLIED and live verification receipts exist.
