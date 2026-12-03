> Production switched on 3 December 2026, 19:45 Moscow.
> VM task-manager-test (1000), SSH task-manager-test/ubuntu/sudo.
> Active Compose: /opt/team-activity-prod/compose.private.json (root0600).
> Kalisto https://team-activity.wisd.me/kalisto/; Mephisto /mephisto/; analytics /lead/.
> Test @experementa1_bot and its five services are STOPPED with data preserved.
> Do not start the old test Compose: port8000 belongs to production.
> Source VPS172.105.249.196 retains independent utilities; its core/PG are stopped.
> Operational map: deploy/corporate-prod/README.md and Explorer docs/TASK_MANAGER_PRODUCTION.md.

# Working agreement

Read `README.md`, `docs/STATUS.md` and `docs/TEST_ENVIRONMENT.md` first.

- This is the canonical Integration Task Manager repository; Mini App is in `services/task-miniapp`.
- The current test bot is only `@experementa1_bot`, profile `mephisto`, on the corporate VM `task-manager-test`. Mini App: `https://task-manager-test.wisd.me/`.
- Use SSH alias `task-manager-test` from `C:\Users\Судак\.ssh\config`, user `ubuntu`, sudo. Verify your own connection. The active private Compose is `/opt/task-manager-test/compose.private.json`; database `task_manager_staging_20261203`.
- The former staging VPS and its SSH aliases, paths and quick tunnels are retired. Historical migration reports are evidence, not operating instructions. Use the cloud deployment and its verified recovery archive.
- `@testmaniken_bot` belongs to separate test analytics, archived without a running cloud service. Do not reuse its token for Task Manager or start duplicate polling.
- Production is a separate target. A test update must not update production; follow the user's actual requested scope. Preserve access policies, account/profile separation, Back navigation and existing functionality.
- Keep credentials, sessions, runtime env, database dumps and real messages out of Git and tool logs. Git push only when requested. Preserve unrelated local changes.
