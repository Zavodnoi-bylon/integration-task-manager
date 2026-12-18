# Occupied advertiser catalog key —18December2026

## Production deployment18December16:28Moscow

Owner explicitly approved deployment and a Kalisto-only retry; Mephisto must
not be refreshed again for this operation. Active advertiser-sync image:
sha256:8807910071b05e32b4c215ff0c66a757cf3ddde52486e4f224e69f1fd21d9ab9
Base826c89a35086retained; only the shared advertiser-sync container changed.
All14other running containers,319prior UUID/key mappings and schema0026 remained
unchanged. Both Mini Apps healthy/public200. Kalisto manual request was claimed
16:28:04Moscow and still RUNNING at16:28:47; completion NOT verified. Estimated
30–60minutes, approximately17:00–17:30Moscow. No Telegram message sent by rollout.

The candidate also includes a narrowly scoped startup-scheduling guard in
app/workers/aio_advertisers.py. AIO_ADVERTISER_SCHEDULE_NOT_BEFORE is an optional
nonnegative finite Unix timestamp; default0retains immediate startup behavior.
It delays only the FIRST scheduled cycle, never manual intake. The deployment
preserved the old worker's next scheduled deadline,19December02:50:38Moscow,
instead of re-running both profiles on restart. The absolute marker expires
naturally and cannot permanently disable later scheduled cycles. Four new tests
prove only Kalisto runs manually during the delay and normal scheduling resumes.

17PostgreSQL and43existing/scheduling regressions passed, plus candidate smoke;
schema-only restore/idempotence and syntax/E9/F/diff checks passed. Final dependency
audit:28packages/0known findings. No new dependencies or migrations.

Before/after Mephisto catalog digest, sync state and refresh request matched.
Only the two Kalisto source full markers were reset and only its existing manual
queue row was requested. AIO controller and producer serialization remain intact.
Runtime source hashes, unchanged environment except the new absolute marker,
worker running/restarts0 and both public pages verified. No new sync exception.

Final build, tests and audit:
/opt/team-activity-prod/build/advertiser-key-collision-release-20261218/
Apply/rollback checkpoint and evidence:
/opt/team-activity-prod/changes/advertiser-key-collision-release-20261218/
APPLIED.json, START_VERIFIED.json, compose.before.private.json and the prior
Mephisto/binding snapshots. Do not restore DB snapshots to roll back code.

Before the retained next schedule, booting the old826worker would immediately
run both profiles because it does not understand the new marker. If bootstrap
fails, stop only sync and repair forward; the guarded apply helper preserves the
old Compose without auto-starting that old loop. Keep Mini Apps/schema/catalogs.
After code replacement and a retry, confirm TA184/184(or the new AIO count), the
Kalisto queue outcome, every old UUID/key pair and the collision record. Do not
wait through the background job in chat or enqueue another Mephisto request.

## Historical preparation checkpoint,15:22Moscow

Mephisto full refresh succeeded14:14:35Moscow:142of142advertisers.
Kalisto/TA manual run failed14:21:09; the scheduled run also failed14:50:38.
Both failures target advertiser_catalog_pkey on the same internal key. The
scheduled read completed184of184parameter requests before its atomic commit
rolled back. Current TA membership is161of184UUIDs, missing23; another16Kalisto
records belong to AI Buying G. The global refresh is NOT complete.

The Explorer owning chat checked all missing UUIDs: exactly one normal derived
catalog_key is occupied by a different already-bound UUID; both UUIDs exist in
AIO. Our read-only checkpoint15:18confirmed Kalisto177total, Mephisto142, TA
last-success still14December, Kalisto refresh failed and Mephisto succeeded.
This is an occupied legacy internal key, not evidence of a random SHA collision.
Its historical reassignment origin has not been independently reconstructed.

## Targeted correction

Only app/services/aio_advertiser_store.py changes at runtime. Normal keys and
all existing profile/UUID/catalog_key mappings remain untouched. A new UUID
whose preferred key is occupied gets another deterministic12hex key. Once
saved, future runs find it by UUID and reuse that key, including after renaming.

Each INSERT attempt is inside a savepoint. Only a primary-key conflict on
advertiser_catalog_pkey advances to another key. Other errors propagate. The
retry is bounded at32attempts; exhaustion rolls back the entire snapshot,
including any earlier updates, and never marks sync successful or skips a UUID.
The UUID-scoped UPSERT also handles two simultaneous inserts of the same UUID
without changing an existing key, notes, priority or external-ID policy.

No schema, API, Mini App, users, tickets, ACL, credential, schedule or transport
change. The shared AIO controller remains mandatory. No production worker or
manual request was changed during this follow-up; no AIO/model/Telegram request
was made by the candidate tests. Production reads and isolated builds only.

## Verification

17real PostgreSQL tests passed, including8new cases: occupied legacy key and
idempotent repeat; multiple occupied candidates; bounded exhaustion/full rollback;
archived key owner; unbound seed owner; deterministic concurrent first reads;
unrelated uniqueness error propagation; identical keys across separate profiles.
39existing catalog/controller/scheduler/AIO regressions passed. One candidate
runtime catalog smoke passed. Current production ticketing DDL restored with
zero user rows; current migrations/idempotence passed. Syntax, E9/F and diff clean.
The tests used an isolated internal Docker network, not production DB mutations.

Candidate: sha256:dec06c4ddc56c1bfec2d3e34c467e84e1f777d43de9e838792451865e543cae8
Rollback/base: sha256:826c89a35086f853528fcc7271cc22affb836766de36015d84d78c98a1cc867b
Private build/tests/schema-only evidence:
/opt/team-activity-prod/build/advertiser-key-collision-20261218/
CANDIDATES.json and TESTED.json identify exact images and checks.

## Historical application plan (superseded above)

Deployment and a new sync were NOT performed as part of this delegated prepare/
verify task. For a separately authorized application, change only the existing
advertiser-sync image, preserving its env/config and all other services. Repeat
only the missing Kalisto flow through the existing manual queue/controller;
Mephisto already succeeded. Verify every old binding, all expected TA UUIDs,
parameter publication, successful request outcome and both runtime catalogs.

Rollback changes only advertiser-sync back to the UUID-safe base826c89a35086.
It may fail again on another occupied preferred key but does not reassign an
already bound UUID. Retain schema0026/readers/catalog/delivery state; never restore
older name-based writer b8347c58 or a whole database dump. The patch needs no DDL.
