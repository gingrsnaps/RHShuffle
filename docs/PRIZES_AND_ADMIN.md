# EmpireDrop USD prizes and admin workflow

## Current announcement

The user-confirmed current race is `2000-code-red-leaderboard-7582tql1zt`, from November 30, 2026, 3 PM EST to the December 30, 2026, 7 PM EST cutoff. Its advertised pool is **$2,000.00 USD**. The application supplies this one source-and-period-specific default even if its first provider refresh is delayed.

No individual USD rewards were present in the supplied saved settings. The raw provider response contains prize accounting in its default currency. The ten USD reward fields therefore begin unconfigured, while the advertised pool is visible. The administrator can publish the intended allocation without editing files.

## Editing the ten rewards

The pool and ten reward fields belong to the same race draft as the link and dates. A changed field invalidates a previous review. Configure all ten rewards, using 0 for unpaid places, or leave all ten blank to publish only the pool. A partially completed allocation is rejected. Configured rewards must total the announced pool exactly.

The “Use rewards total as pool” action changes the draft pool explicitly. Validation reviews those values; publication saves the exact reviewed copy. A failed or stale request retains the draft and the published race. Editing another provider does not change EmpireDrop prizes.

The public podium and table display the published USD place rewards. Rewards remain visible for open positions and during a provider outage. Empty reward settings and zero-dollar rewards are distinct. Tied players share their provider place's reward; the page does not invent individual settlement amounts from a truncated visible ranking.

## Currency contract

The [official developer portal](https://developers.empiredrop.com/) and bundled [OpenAPI specification](empiredrop-openapi.yaml) distinguish ranking amounts from prize amounts:

| Value | Contract |
|---|---|
| ranking[].total | Integer minor units in race.currency for a WAGER race |
| race.total_prizes | Minor units of the site's default currency |
| prizes[].amount | Minor units of the site's default currency; tied players share that rank's award |
| race.ranks_limit | Leaderboard capacity, independent of whether every place has a reward |

The current ranking uses USD. That does not make raw provider prizes USD. Local announced rewards are explicitly entered and stored as USD cents; no floating-point conversion or FX request is needed to show them.

## Scoped storage and recovery

The optional admin record `empiredrop_prizes` contains race_slug, start_time, end_time, currency USD, pool_minor, basis admin_announced, and rewards_minor. A reward mapping is either empty or contains keys 1 through 10 with nonnegative integer-cent values. A pool of null means explicitly unannounced; zero means $0.00.

Current verified snapshots carry the matching `prize_announcement`. Historical projections expose a safe formatted prize_pool, including the reward mapping when one was configured. Existing historical terms are never overwritten by today's configuration. Full recovery includes both current and historical terms, and its change fingerprint notices prize-only edits.

The public view resolves rows, dates, source, and prizes from one captured admin snapshot. Records from another source or period are never reused as the current announcement.
