> Production switched on 3 December 2026, 19:45 Moscow.
> VM task-manager-test (1000), SSH task-manager-test/ubuntu/sudo.
> Active Compose: /opt/team-activity-prod/compose.private.json (root0600).
> Kalisto https://team-activity.wisd.me/kalisto/; Mephisto /mephisto/; analytics /lead/.
> Test restored 19 December2026: @experementa1_bot, /test/, DB task_manager_staging_20261219.
> Four isolated test services; host8771, owner-only; no AIO sync/Explorer.
> Do not start the archived port8000 configuration; see docs/TEST_ENVIRONMENT.md.
> Source VPS172.105.249.196 retains independent utilities; its core/PG are stopped.
> Operational map: deploy/corporate-prod/README.md and Explorer docs/TASK_MANAGER_PRODUCTION.md.

# Working agreement

Read `README.md`, `docs/STATUS.md` and `docs/TEST_ENVIRONMENT.md` first.

- This is the canonical Integration Task Manager repository; Mini App is in `services/task-miniapp`.
- The current test bot is only `@experementa1_bot`, profile `mephisto`, on the corporate VM `task-manager-test`. Mini App: `https://team-activity.wisd.me/test/`.
- Use SSH alias `task-manager-test` from `C:\Users\Судак\.ssh\config`, user `ubuntu`, sudo. Verify your own connection. The active private Compose is `/opt/task-manager-test/compose.private.json`; database `task_manager_staging_20261219`.
- The former staging VPS and its SSH aliases, paths and quick tunnels are retired. Historical migration reports are evidence, not operating instructions. Use the cloud deployment and its verified recovery archive.
- `@testmaniken_bot` belongs to separate test analytics, archived without a running cloud service. Do not reuse its token for Task Manager or start duplicate polling.
- Production is a separate target. A test update must not update production; follow the user's actual requested scope. Preserve access policies, account/profile separation, Back navigation and existing functionality.
- Keep credentials, sessions, runtime env, database dumps and real messages out of Git and tool logs. Preserve unrelated local changes.
- The owner requests a GitHub push after each project commit unless explicitly asked to keep it local. Use remote `github` and verify `main` after a normal fast-forward push. Never force-push. Remote `origin` points to GitLab, which requires a separate request. This does not authorize deployments.
