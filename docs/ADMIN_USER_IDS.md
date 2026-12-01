# EmpireDrop user IDs

The authenticated EmpireDrop admin page shows the exact identifier returned as `ranking[].user.hash_id` by the supported affiliate-partner race API. The application stores it as `provider_id`. The provider can mask names; the ID still distinguishes the account represented by each row.

| Admin area | Behavior |
|---|---|
| Published standings | Full ID below the player name, with Copy ID |
| Validation preview | Expand Preview players & user IDs to inspect the reviewed rows before publication |
| Saved race history | Each recorded row keeps its own saved ID and has the same copy action |
| Legacy row without an ID | ID not available; no identifier is inferred |

Copy ID copies only the ID. The interface reports success or a failure to copy. Where browser clipboard access is unavailable, the displayed ID remains selectable for manual copying. Long IDs wrap instead of widening the page. Unchanged background status refreshes preserve keyboard focus and selected ID text.

IDs already present in the current store need no provider request or migration to display. A successful provider update can fill missing IDs in current results. Archived rows retain the exact IDs they had when recorded; they are not matched later by name.

Current snapshots, archives, and full private recovery exports preserve `provider_id`. The normal race-only Shuffle backup is separate; use the full private recovery export when transferring both providers and their history.

The public page and public JSON continue to use masked names and a separate per-race opaque `id`. That public identifier supports placement movement and is not the EmpireDrop user ID. No raw provider IDs are added to public responses or general diagnostic exports.

This release changes presentation of existing provider identity data. The current race, $2,000 USD pool, configured top-ten placement rewards, Eastern schedules, and provider polling remain as previously configured.
