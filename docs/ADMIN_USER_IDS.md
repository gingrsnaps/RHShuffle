# EmpireDrop history and identifiers

## Reading a race

**Admin → EmpireDrop → History & IDs** shows saved races in reverse order of their ending times. Each entry includes dates, the last confirmation, and the prize pool if recorded. Previously replaced snapshots remain available to admins even if their dates are missing or their cutoff has not yet passed. The public list includes only completed periods with a confirmed partner ranking in USD and an official race identifier.

| Identifier | Source | Where it appears |
|---|---|---|
| Race ID | `race.slug` | Public and admin, with an official race link on the public page |
| Edition | `race.number` when present | Race details |
| Player ID | `ranking[].user.hash_id` stored as `provider_id` | Admin standings, validation preview, saved results and full private recovery |
| Public row ID | Opaque ID scoped to the race | Current public leaderboard for movement tracking |

Search the archive by player name, exact ID or part of an ID, race name or race slug. **Copy ID** copies the original string with case and leading zeroes intact. If clipboard access is unavailable, select the displayed ID manually. The public history response contains masked names and no player identifiers. Empty or missing IDs remain unavailable. A Steam ID, display name or placement cannot be substituted for an EmpireDrop ID.

## How history is saved

At the published cutoff, history immediately includes the confirmed live snapshot even if the server has yet to check the source again. The next normal write preserves the finished standings in the archive. Replacing a race also saves the previous snapshot. Records use the official slug and the exact period together. Repeated checks update the same record. The archive retains the most recent 24 stored records and the published snapshot is kept separately.

An ongoing race is excluded from public history. Standings saved before the cutoff are marked as provisional. A post-cutoff check remains a last confirmed result, since the provider can cache data. Wagers use the saved USD values and rewards use the original announcement by source rank. If there is no saved payout allocation, a dash appears.

## Retrieve a missing race

Superadmins can use the **$2,000** shortcut or paste the official link or slug, then select **Retrieve history**. The November race ID is `2000-code-red-leaderboard-7582tql1zt`.

The server validates the race through `GET /api/v1/affiliate-partner/races/{slug}` with the configured partner credentials. The discovery list only covers running races. A successful lookup saves the returned ranking as one record. It never merges separate results by masked username or placement. The original scoped prize terms are retained. A local recovery copy is made before writing a changed archive.

An unknown race, wrong identifier, unfinished period, invalid or missing ID, empty result, or shorter ranking than the one saved is rejected. In these cases the existing standings remain available. If the provider no longer supplies a ranking, check an earlier full private recovery export. Do not publish another race to force archiving.
