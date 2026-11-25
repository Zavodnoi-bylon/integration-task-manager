# Telegram as the Mini App entry point

Implemented after checkpoint `3214187`. Deployed to both production profiles on
25 November 2026 as part of `a61847d`; observed checks and rollback: [STATUS](STATUS.md).

Both Kalisto and Mephisto polling processes register only:

- `common`: `/start`, `/help`, `/menu` and a catch-all redirect for old callbacks;
- `drafts`: forwarded text/captions, batches and the preceding draft comment.

Creating/editing tickets, public/internal conversation, status changes and Postbacks
are available through the authenticated Mini App. Old handler files are retained for
history and compatibility tests but are not registered by `build_dispatcher`.
Buttons in previously sent messages cannot execute those handlers. They answer with
an entry button; known ticket callbacks link to that ticket. Authentication and
profile/visibility checks still happen in the Mini App backend.

## Launch and notifications

The optional profile-specific `MINIAPP_URL` overrides the launch target. Without it,
the bot reads the user's existing Telegram Web App menu, then the default menu.
No production hostnames or bot tokens are embedded in source. If menu lookup fails,
the entry message still instructs the user to use Telegram's application menu.

Mini App workers use `MINIAPP_URL` or the existing `ALLOWED_ORIGIN` to add a Web App
button to notifications. `ticket_id` in the link is the internal ticket ID; displayed
numbers remain profile-specific. The frontend opens the ticket only after normal
authentication. Forwarded-offer batch assembly is unchanged.

Legacy completion notifications never include the internal-note parameter, even
if called directly. They contain a neutral completion message and a Mini App link.

## Revocation and migration

Apply `services/task-miniapp/migrations/0018_preserve_membership_revocation.sql`
before starting the changed applications. It replaces the registration/startup
functions without modifying existing migration files or changing stored tickets.

Re-registration updates identity information, preserves a revoked membership and
does not change its role. Startup role synchronization skips revoked memberships.
The polling bot also checks membership before registration/intake; revoked users
cannot submit forwards or comments. Mini App already rejects inactive membership.
Restoring access must be an explicit administrative action, not `/start`.

New users retain the existing onboarding policy. Buyer-specific closed enrollment,
new capabilities and supervisor transitions are not part of this change.

## Frontend reliability

Completed tickets have no public/internal message composer. Reopen remains available
under the existing authorization rules. Mutations block repeated button presses.
Identical in-flight POSTs share a request; uncertain outcomes retain their UUID for
retry and reload. Only a SHA-256 digest of the request/session and its UUID are stored
in session storage. Bodies, CSRF tokens and Telegram identity are not stored there by
this mechanism. A confirmed response clears the key so a new deliberate send works.

## Verification and release

- Bot tests include dispatcher-fed callbacks, forward/comment intake, revoked users
  and notification privacy for both profiles.
- Node behavior tests cover retries after lost replies/reload, simultaneous sends,
  changed payloads and the completed composer.
- PostgreSQL integration verifies revoked client/supervisor/technician/admin across
  both profiles. `tests/verify_membership_upgrade.py` rehearses `0017` dump/restore and
  `0018` upgrade on synthetic disposable data only.
- Apply to staging first, confirm existing per-user menu URLs, forwarded batches,
  ticket deep links and Back navigation; production needs a separate rollout.
- Old application images can reactivate memberships only if the new migration is
  also rolled back. Preserve `0018`; rollback must not restore the old SQL functions.

Observed verification on 25 November 2026: Python 3.12 with separate bot/Mini App
environments, 96 bot tests and 141 Mini App tests passed with networking disabled.
On disposable PostgreSQL 16, a synthetic `0017` dump was restored, `0018` applied
exactly once, and both fixture tickets and both revoked memberships preserved.
All 16 PostgreSQL integration tests passed. Seven Node behavior tests passed locally.
Those isolated test runs used no production data and redeployed no running app.
The later authorized production rollout is recorded in [STATUS](STATUS.md); a full
post-release user flow in the real Telegram WebView was not executed.
