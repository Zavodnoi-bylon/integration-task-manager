# Production rollout — 16 December2026,13:08Moscow

Owner acceptance,16December2026: the owner tested the published changes and
confirmed: «Тест провел. Всё работает». The release is accepted as working.

Owner explicitly approved production deployment in this chat. Applied13:07:29MSK;
verified13:08:40MSK. Code50b68f7; deployment/verification receipts are private at
`/opt/team-activity-prod/changes/owner-diagnostics-multigeo-20261216/`.

Images: Kalisto7980f0ddc6c0 / Mephistoc99d3b2a3402. Both healthy,restarts0;
other18containers identical in ID/image/start/state/restart count, runtime env
unchanged. Exactly11source/staticfiles per image match the tested candidate hashes.
No migration, previous-ticket modification, production test ticket or model replay.

Both actual Mini App packages passed bounded forced-READ-ONLY API smoke against
canonical PG using ephemeral memory sessions: ownerID8989453853 can list/open
submitted Mephisto#309 from either profile with its no-rate/multigeo flags intact;
another active user gets403; normal foreign-ticket settings remain404 in Kalisto.
Mephisto creation-settings returns200 from the submitted draft. Synthetic rate/GEO
conflicts return422 before mutation. No new persisted sessions were created by smoke.

Real public HTTPS pages and all4versioned assets per profile returned200. Static
content digests match the asset URL versions; anonymous owner API returns401.
Cloudflare rejects defaultPython-urllib UA with1010; normal browser UA returned200
from both VM and the workstation. No Cloudflare/security setting was changed.

Owner navigation: reopen the Mini App → Создать → Все черновики. Own draft list
remains editable through its existing path; the separate global view is read-only.
Filters include both profiles, author/draft/public-ticket search and draft/submitted
states. Owner ticket cards show Настройки при создании. Future selections are stored
atomically in metadata; historical tickets use the submitted draft, or explicitly
show partial preserved history.

Verification before rollout:227Python/109Node, Ruff/JS syntax; native-image isolated
PostgreSQL tests on both profiles,5Kalisto/12Mephisto targeted checks, real-data
READ-ONLY candidate probes. Dependencies unchanged;15December audit22packages each,0known
vulnerabilities. No Git push requested/performed.

Rollback: read the private Compose checkpoint in the changes directory, change ONLY
`kalisto-web`/`mephisto-web` images in the CURRENT Compose back to recorded bases
2daa1d7e70e9/3cab37a6626b, then `up -d --no-deps --no-build --wait` those two services.
Do not restore the whole historical Compose or any database data. Current source
settings remain compatible; previously saved creation metadata can remain present.
