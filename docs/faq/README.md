# Profile-specific Mini App FAQ

`kalisto/` and `mephisto/` each contain `FAQ_CLIENT.md` and `FAQ_TECHNICIAN.md`.
The authenticated `/api/help` endpoint selects by server profile and current role.
Clients and supervisors receive client help; technicians and admins receive staff help.
Mephisto buyers receive `mephisto/FAQ_BUYER.md`, limited to their general-task flow.
Request parameters cannot select another profile or audience.

Docker packages this directory under `/app/help/faq`. Missing profile content fails
with the existing unavailable response; it does not fall back to another bot's FAQ.
The old `docs/FAQ_CLIENT.md` and `docs/FAQ_TECHNICIAN.md` are historical shared copies,
not the active Mini App help source. Keep future updates in these profile directories.

User-visible differences:

- Kalisto: structured Destination fields, catalog or new advertiser selection,
  optional important comments; new-advertiser passthrough and buying flags for
  users with the corresponding team capability.
- Mephisto/TheRaw: source offer text, new advertisers processed by the existing
  formatter flow, optional important comments.
- Both: title search, 50-row pagination, permissions, CAP categories, private drafts,
  General review, Destination completion, Postbacks and separately allowed analytics.

Reviewed 2026-11-30 against the deployed profile flags: Kalisto has structured,
editable automatic naming and labeled landing rows; Mephisto has offer-text parsing,
source/approach choices, a compact Summary with the Explorer handoff, and buyer/BDM
team permissions. Published help is a short guide to the user's available actions.
Keep deletion, session internals, sync schedules, infrastructure and owner/operator
details in project documentation, outside these user-facing files.
