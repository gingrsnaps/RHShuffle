# RedHunllef Wager Race

**Full project · 2026.12.31-empiredrop-history-ids**

This folder includes the prior manual Shuffle schedule, Top 15 admin tables, Shuffle history, EmpireDrop reward editor, and the new EmpireDrop history and ID tools. No previous patch is required.

## Keep your saved results

Before updating an existing installation, download the **full private recovery export** in Admin → Settings and follow [UPDATE.md](UPDATE.md). Keep the server’s current data and private configuration. This package contains the earlier private setup files. Live results and later account changes belong to your installation.

From inside the extracted `redhunllef/` folder run the following commands.

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python wager_backend.py
~~~

## Find the completed race

- **Public** → choose EmpireDrop, then History. You can also open `/history?provider=empiredrop`. Confirmed standings become available at the end of the period without changing the selected race.
- **Admin** → EmpireDrop → History & IDs. Search by race name, race ID, player name or EmpireDrop user ID. Select **Copy ID** beside the desired player. The official race ID appears above the table.
- **Missing results or IDs** → as Superadmin, select **Use $2,000 race · Nov 30 – Dec 30, 2026** and then **Retrieve history**. For another finished race, paste its exact official Code Red race link or slug instead. The server saves verified results to public history and leaves both published boards and the draft unchanged.

Retrieval depends on the partner API still returning rankings with user IDs. If an ID is unavailable, the row says so. Keep any older full recovery exports that contain those IDs. Take another private export after a successful retrieval.

## $2,000 Code Red race

[Official race on EmpireDrop](https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt) · `2000-code-red-leaderboard-7582tql1zt`

| Boundary | Eastern time | API / stored value |
|---|---|---|
| Start | November 30, 2026, 3 PM EST | 1796068800 |
| Last included second | December 30, 2026, 6:59:59 PM EST | 1798675199 |
| Website closing cutoff | December 30, 2026, 7 PM EST | 1798675200 |

This selected custom period stays published until an admin publishes another race. The monthly template remains available for future races with matching provider dates. A different saved race or published period takes precedence over the default. See [docs/ADMIN_USER_IDS.md](docs/ADMIN_USER_IDS.md) for identity and retrieval rules.

## EmpireDrop prize pool and placement rewards

The published November 30, 2026–December 30, 2026 Red race now shows its **$2,000.00 USD advertised prize pool** in the public countdown card and the admin summary. That confirmed announcement remains visible before a provider refresh and during an outage. It belongs only to the exact current race link and date window.

Admin → EmpireDrop includes **ten editable USD placement rewards**, alongside the race link, calendar, and prize-pool amount:

1. Enter the announced USD pool.
2. Enter rewards for places 1–10. Use `0` for an unpaid place. Leave all ten fields blank if a USD allocation has not been announced.
3. Review the live allocated total and remaining amount. **Use rewards total as pool** explicitly makes the pool equal the allocation when that is your intent.
4. Select **Validate draft**, review the source, calendar, pool, and rewards, then **Publish verified race**.

A configured ten-place schedule must add up exactly to the announced pool. Amounts use integer cents; negative, excessive-precision, incomplete, or unbalanced allocations cannot publish. Invalid money fields are rejected before an upstream request. Editing a prize invalidates the previous review. Publication uses the reviewed values, and the source, dates, rewards, and standings save together.

Public top-three cards and positions 4–10 show configured place rewards in USD and update with the normal saved-data feed. Explicit zero rewards display $0.00; unconfigured rewards remain unannounced. A provider position determines the reward, including ties; tied players share the amount assigned to that place. The interface does not claim that ten leaderboard positions necessarily means ten paid places.

The provider's OpenAPI contract says its raw prize amounts use the site's default currency; only ranking totals follow `race.currency`. Therefore the API's raw prize pool is not relabeled USD. The user-confirmed $2,000 pool is restored, while an individual USD payout split is published only after it is configured. This release does not bundle an invented payout allocation.

Changing the draft source or dates clears a carried-over pool and rewards. The current Red race shortcut restores its known $2,000 pool without inventing placement amounts. Published and archived prize terms survive restart and full recovery, and old validation tickets cannot overwrite a newer prize edit.

## Race editor

EmpireDrop administration uses a wider desktop layout with the editor beside a compact published-race summary and standings. Mobile uses a single readable column. The summary shows the pool, participants, dates, and connection state; advanced controls remain secondary.

- Paste an official https://empiredrop.com/c/red/ race link or a bare slug. A blank link means automatic selection of a race matching the draft dates.
- **Validate draft** checks the values currently in the editor. It does not change the published race.
- A valid source with different dates shows both windows and offers **Use provider dates in this draft**. Copying dates still requires validation.
- **Publish verified race** atomically saves the source, calendar, USD prize announcement and placement rewards, and validated wager snapshot. The public board can use the verified results immediately.
- A validation is scoped to the current administrator, connection, and published EmpireDrop settings. It expires after five minutes. Changes or conflicts require validation again.
- Successful saves update the page inline. Failed requests retain the draft. Fields are held steady while an operation is in progress.
- Old separate source/date write routes reject stale editors without changing state.

The provider owns its race window. The modern API cannot recalculate one race's aggregate totals for arbitrary local dates. Future race links can be inspected directly; the discovery list contains only running races.

## Shuffle administration

Shuffle players opens on Top 15. The unfiltered Top 15 view and Shuffle status each show all 15 rank positions. Only actual qualifying players receive names, amounts, copy buttons, or edit actions; remaining slots say Open position. Source-record counts, qualifying-player counts, saved Eastern dates, and the last confirmation explain why fewer than 15 names may be available. A weighted wager of at least $0.01 is required, as before. All loaded players and searches remain available, and CSV exports contain actual records only.

Schedule changes use Review & save settings, followed by Confirm and publish race. The published period stays visible beside the draft. An unconfirmed review remains marked as unpublished; Discard draft returns to the published settings. Date shortcuts only prepare a draft, and a slow shortcut response cannot overwrite newer typing. Provider checks and public refreshes keep their existing cadence.

## Defaults and timing

| Item | Behavior |
|---|---|
| Both public headings | RedHunllef Wager Race |
| Initial public tab | Shuffle; an explicit provider=empiredrop link opens EmpireDrop |
| Shuffle | Exact saved start and end in Eastern Time; no automatic date advancement |
| Tuesday-week shortcut | Fills a draft Tuesday 6 PM → next Tuesday 6 PM; requires review and confirmation |
| Code Red reference race | Nov 30, 3 PM ET → Dec 30, 7 PM ET |
| Future EmpireDrop monthly template | 28th at 6 PM ET → next 28th at 6 PM ET |
| Wager currency | USD |
| Public saved-data polling | 90 seconds |
| Shuffle provider baseline | 90 seconds |
| Code Red upstream interval | 300 seconds, as advertised by the provider |
| Countdown | Local one-second tick |
| Placement arrows | 45 seconds |
| EmpireDrop admin status | Saved-status reads every 15 seconds |

All calendars use America/New_York and preserve Eastern wall time through daylight saving. Longer provider cache and Retry-After deadlines are honored. An unchanged successful response is a confirmation; it is not a connection failure.

## Current provider contract

Use the [EmpireDrop developer portal](https://developers.empiredrop.com/) and the supplied OpenAPI contract in docs/empiredrop-openapi.yaml.

- GET https://api.empiredrop.com/api/v1/affiliate-partner/races discovers running races.
- GET https://api.empiredrop.com/api/v1/affiliate-partner/races/{slug} supplies race metadata and ranking.
- Both X-Public-Key and X-Private-Key are sent to the fixed API host.
- The deprecated /api/v1/race/affiliates/{publicKey} endpoint is not an active fallback.
- Race metadata supplies dates, type, engine, currency, cache duration, and capacity.
- Ranking amounts come from integer total and unit fields, with Decimal minor-unit conversion. Formatted total_value text is not used for arithmetic.
- Native USD does not call an exchange-rate service. Existing EUR support uses a verified dated reference rate; failed conversion retains confirmed USD data for the same source/period.
- Prize metadata has its own currency semantics. The race title and ranking currency do not silently overwrite configured USD prizes.

The public projection contains masked names, USD totals, and opaque row identifiers. API credentials and raw account records remain outside it.

## Saved state, history, and recovery

JSON writes use file locking, revision checks, fsync, and atomic replacement. A failed publication cannot leave a new source with old dates, a new calendar with old-period wagers, or unreviewed prize terms. Public and admin projections use one consistent settings snapshot so a concurrent edit cannot label old rows with a different source or pool.

Shuffle history shows up to four recent completed periods, including explicitly saved custom dates. Exact-period saved snapshots appear immediately while the historical provider check is pending. These are labeled Saved standings and provisional until Shuffle confirms the period. Unknown historical prizes stay unannounced; current-race prize settings are not substituted into older periods. Provider failures retain the saved rows, and page views never trigger provider requests. History reads and refreshes do not change the published calendar.

The app archives confirmed EmpireDrop results at closing and before a period or source is replaced. The archive holds up to 24 distinct date and source combinations, plus the published snapshot stored separately. It records the last confirmed ranking, conversion details and saved prize terms. Use the full private recovery export to transfer those results between installations.

Shuffle dates are always manual. Saving a Tuesday-to-Tuesday range, passing its cutoff, restarting, or restoring a backup never advances it. Legacy recurrence flags are retired while keeping the saved start/end, overrides, snapshots, and archives. The migration preserves valid historical dates as well. Publishing a different period explicitly archives the old race before selecting the new one.

Accounts, password hashes, signing material, credentials, and inactive legacy records are retained. Boss and arcade routes, workers, templates, and assets remain absent.

The included hosting spec still uses local JSON. A host that replaces its local filesystem needs a current recovery seed or a durable state path on replacement. See UPDATE.md for safe deployment and rollback; this application update does not provision external hosting storage.

## Validation

See VALIDATION.md for executed checks and live-test limits.

~~~bash
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs tests/test_admin_uniform.cjs tests/test_admin_top15_frontend.cjs tests/test_admin_schedule_frontend.cjs tests/test_history_frontend.cjs
~~~

The optional history browser suite uses tests/serve_ui_fixture.py --history and tests/test_empire_history_browser.cjs with Playwright/Chromium as development tools. They are not production dependencies. Synthetic fixtures never include real provider credentials or modify production state.

