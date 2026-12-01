# EmpireDrop supported API and verified race

References: [EmpireDrop's developer portal](https://developers.empiredrop.com/), the supplied Partner Public API **v2.0.1** specification in [empiredrop-openapi.yaml](empiredrop-openapi.yaml), and the dated, sanitized [December 1 verification record](EMPIREDROP_VERIFIED_RACE_20261201.json). The live observation is evidence from that time, not a guarantee of an unchanged ranking.

## Current recommended source

The verified source is [2000-code-red-leaderboard-7582tql1zt](https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt), published with a **custom** period matching the provider:

| Field | Verified value |
|---|---|
| Type / engine | `WAGER` / `RANKING` |
| Start | November 30, 2026, **3 PM EST** (`2026-11-30T20:00:00Z`) |
| Provider's final included second | December 30, 2026, **6:59:59 PM EST** (`2026-12-30T23:59:59Z`) |
| Website's exclusive countdown cutoff | December 30, 2026, **7 PM EST** (`2026-12-31T00:00:00Z`) |
| Ranking currency | Native `USD` |
| Provider cache | `300` seconds |
| Provider ranking capacity | `ranks_limit: 10` |
| Observed ranking | Eight returned players, all with nonzero totals, on December 1 |

The ten-position capacity is separate from the number of returned players. Missing positions are not invented. EmpireDrop follows its own provider capacity, bounded to 100 displayed/saved rows; Shuffle retains its separate Top 15.

## Request and amount contract

| Operation or field | Application behavior |
|---|---|
| List running races | `GET https://api.empiredrop.com/api/v1/affiliate-partner/races`; metadata only, no ranking |
| Read a selected race | `GET https://api.empiredrop.com/api/v1/affiliate-partner/races/{slug}` |
| Authentication | Both `X-Public-Key` and `X-Private-Key` headers |
| Supported leaderboard | `WAGER` type and `RANKING` engine |
| Wager amount | `ranking[].total` is an integer in minor units; `ranking[].unit` must match `race.currency` |
| Player identity | `user.hash_id`; `user.name` may already be masked by the provider |
| Period | The provider race owns its dates; no arbitrary local date-range query is sent |
| Refresh budget | At least 90 seconds, at least `race.cache_duration`, and any active retry delay |

For native USD, `12345` minor units becomes **$123.45** using decimal arithmetic. Provider order is preserved, and the original provider position remains available as `source_rank`. The deprecated `/api/v1/race/affiliates/{publicKey}` adapter and configurable field mappings are not used. Retired settings are accepted only as migration input.

EUR races remain supported through an explicitly verified EUR-to-USD conversion: divide by 100, multiply by a finite validated decimal reference rate, then round to cents with `ROUND_HALF_UP`. The selected native-USD race requires no exchange-rate request. The optional reference service is [Frankfurter's official API](https://frankfurter.dev/) at `https://api.frankfurter.dev/v2/rate/eur/usd`; rates normally cache for 12 hours, with bounded outage reuse up to seven days. Provider credentials are never sent to that host.

## Selection, dates and publication

A full official code-red race link or a slug selects that source. Blank selection enables discovery of running compatible races matching the saved period. Discovery prefers one unique native-USD match; otherwise it accepts the sole eligible match. Ambiguity requires an explicit selection. The list endpoint excludes scheduled and completed races, so an explicit or previously resolved slug is read directly when available.

Provider start timestamps must match exactly. The provider end must equal the saved exclusive cutoff or its immediately preceding second. Timezone-free timestamps and arbitrary one-hour tolerances are rejected. A custom future period waits for its start before background checks.

`POST /admin/empiredrop/preview` checks the draft source, provider dates, ranking and USD amounts without changing the published race. A mismatch shows both periods and cannot be published. A matching preview produces a session-bound validation token valid for five minutes. `POST /admin/empiredrop/publish` atomically saves the reviewed source, dates and confirmed snapshot. Changed connection/selection state, an expired preview, or a conflicting settings revision prevents publication.

## Failures, history and recovery

Network time/body limits, redirect rejection and record validation prevent partial or mislabeled standings. Same-period/source failures retain the last confirmed results. A closed race returning an empty ranking retains a previously confirmed nonempty result. In-flight replies for superseded settings cannot overwrite the new selection; HTTP 429 retry budgets survive administrator edits and rejected publication attempts.

Replacing a source/period or crossing a monthly boundary preserves prior confirmed results in `empiredrop_history`, bounded to 24 distinct period-and-slug records. The archive retains rows, source dates and currency provenance, survives restart, and is included in recovery exports alongside the current cache. History is labeled **last confirmed**, not final winners. Public responses expose masked names and opaque per-race identifiers; detailed history is restricted to admin.

## Explicit USD prize announcements

This release restores the user-confirmed $2,000 USD pool for the exact current race and provides an administrator-editable ten-place USD allocation. These are explicit announcement settings, not a reinterpretation of raw provider prize currency. They are reviewed and published atomically with the source and dates, retained through failures/restart/recovery, and scoped to that exact race. See [PRIZES_AND_ADMIN.md](PRIZES_AND_ADMIN.md).
