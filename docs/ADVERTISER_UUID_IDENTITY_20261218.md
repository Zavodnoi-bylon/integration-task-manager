>18December16:28Moscow: occupied-key worker fix deployed, Kalisto-only retry
>RUNNING; Mephisto142unchanged. [Actual deployment](ADVERTISER_KEY_COLLISION_20261218.md).

> Follow-up18December: Kalisto failed on an occupied internal key; the global
> update did not complete. [Tested worker-only candidate, not deployed](ADVERTISER_KEY_COLLISION_20261218.md).

# AIO advertiser UUID identity — 18 December 2026

## Verified production state, 13:35 Moscow

Owner requested a full refresh for both bots, matching advertisers by AIO UUID.
Migration0026 and the compatible catalog readers/writer were applied13:34:37Moscow.
Both per-profile full refresh requests were claimed13:34:37; they were still
RUNNING at13:34:58. Completion has NOT been verified. Estimated duration45–90min,
approximately14:20–15:05Moscow, subject to the shared AIO queue and upstream.

Active images:
- kalisto-web: a43ffe38bcfd17ee71756c46b6cbd76a39f092b0728cfc5833b7574e5d06a807
- mephisto-web: 3c65fa4528accf98531fc264012f9500f1d25710d0dd7a34b04a50501189c97a
- advertiser-sync: 826c89a35086f853528fcc7271cc22affb836766de36015d84d78c98a1cc867b

Two Mini Apps healthy, both public pages200, all three processes running/restarts0.
All316prior profile/UUID/catalog_key bindings preserved. Membership policy and
environment unchanged; the other12running containers were unchanged. Test bot
remains stopped. No Telegram message, ticket or model request was created.

## Cause and targeted correction

The old schema required a unique normalized advertiser name per bot. The sync
also matched an already UUID-bound record by name when its UUID differed. This
could rebind records and the unique-name constraint caused failed full cycles.
Read-only controller preflight found:

| Source alias | Listed | New UUIDs | Name conflicts with different UUID |
|---|---:|---:|---:|
| ai-buying-g |16|0|0|
| ta |184|23|18|
| theraw |142|3|5|

All writes now match an existing bound record by (profile_key,aio_uuid). A rename
keeps catalog_key; an equal name with another UUID creates a separate record.
The UUID unique index is retained. The unique-name constraint is replaced by a
normal search index; only unbound legacy seed names remain unique.

Legacy seeds may acquire their FIRST UUID by name only when the incoming name is
unambiguous and the seed has no UUID. Ambiguous unbound seeds are retained but
archived. Seed refreshes never overwrite AIO parameters or change a bound UUID.
Duplicate UUIDs in one incoming snapshot fail before writes. DB catalog readers
allow equal names under distinct catalog_key values; static seed-file validation
still rejects duplicate names. Existing draft selections keep their old keys.

Sources: app/services/aio_advertiser_store.py, app/services/advertiser_catalog.py,
services/task-miniapp/migrations/0026_advertiser_uuid_identity.sql,
tests/test_advertiser_uuid_pg.py. No frontend/API contract or dependency changed.

## Verification and deployment

9actual PostgreSQL tests: name collision/new UUID, rename/name swap, stable keys,
legacy first bind, ambiguous seed, reseeding, duplicate UUID rejection, profile
isolation and preserved UUID uniqueness.39existing catalog/controller/priority/AIO
regressions pass.5candidate runtime catalog smokes pass. Real production
ticketing DDL was restored without user rows; migration and second idempotent run
passed. E9/F lint and syntax/diff checks passed.

Only3services required a production change. The actual polling processes import
common/drafts and do not import the catalog; their unused candidates were not
deployed. Fresh dependency audits of changed services: worker28packages and each
web22packages, zero known findings. Audit of the unchanged historical polling
image found old aiohttp/python-dotenv findings; retained separately as existing
debt, not silently upgraded in this catalog task.

Only advertiser-sync was stopped while the configuration tables were backed up.
Compatible web readers were started, then0026 applied under the standard
migration advisory lock. Old keys and membership policy were rechecked before
forcing a full refresh and enqueuing the two existing per-profile manual jobs.
The same singleton worker/shared controller/coordinator performs the work;
no duplicate sync process, direct AIO fallback or extra schedule was introduced.

Private server build/tests/schema-only dump:
/opt/team-activity-prod/build/advertiser-uuid-20261218/
Private configuration/catalog backup and receipts:
/opt/team-activity-prod/changes/advertiser-uuid-refresh-20261218/
PREFLIGHT.json, APPLIED.json, START_VERIFIED.json record actual checkpoints.

## Next bounded check and rollback limits

Check per-profile refresh completed_at/outcome, all3source last_full_at and
successful tenant log summaries. Verify old UUID/key pairs are unchanged and
new UUIDs/parameters reached both runtime catalogs; inspect active same-name
rows separately. The342preflight rows are an observation, not a final count
guarantee if AIO changes during the cycle. Do not wait/poll the entire job in chat.

After0026, never restore the old name-based writer/readers over newly distinct
UUID rows. On failure stop only sync and repair forward while preserving the
compatible readers/schema and all data. Restore of the former name constraint
requires a separate conflict review; do not merge/delete advertisers to force it.
Do not restore a whole old PostgreSQL dump or change users/tickets for rollback.

## Follow-up18December14:19Moscow

Mephisto full refresh SUCCEEDED14:14:35Moscow:142listed,142detailed,
142database rows committed. Runtime catalog exposes all142active records;
Kalisto still shows177while its Traffic Angels full cycle is running.
AI Buying G completed13:39:29,16listed/detailed/committed. The global update
is NOT complete yet. Both Mini Apps healthy/public200; sync running/restarts0.
All316prior UUID/catalog_key mappings remain intact; no post-cutover sync
exception was found in the worker logs.

The observed Mephisto failure alert was opened/sent13:14:42, BEFORE the UUID
cutover. It referred to the OLD failed manual attempt17December15:07Moscow.
During the long replacement run its incident detail changed to “not completed
in30minutes”; that threshold did not mean the new run had failed. Both Mephisto
incidents resolved and recovery notifications were sent by the existing watcher
at14:17:30. Current incident active flags are0. No monitor rule was modified.

Read-only evidence: runtime-check-1417.private.log and CHECK_1418.json in the
existing private change directory. No messages sent by this check; no database
or runtime modifications. Do not restart the successful Mephisto job or poll
through completion of the remaining Kalisto background cycle in chat.
