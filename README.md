# RedHunllef Wager Race — V3 Clean (No Calculator + Preserved Prizes + Fast Sync)

Release **2026.12.19-v3-clean**. Uses the clean V3 obsidian/crimson interface with the RTP calculator removed, both Shuffle and EmpireDrop prize schedules preserved out of the box, all JavaScript syntax bugs fixed, and fast automatic Shuffle syncing enabled:

* **Clean V3 Layout (No Calculator):** Removed the RTP & Target-Rank Wager Simulator completely from `index.html`, `dual-modern.css`, and `v3-experience.js` (keeping V3's clean hero, countdown progress bar, elevated Top-3 podium, order-book depth table, Find My Rank + Next-Tier Gap bar, `Ctrl K` Command Palette, 3 themes, Kick live theater bar, PNG share cards, and simplified sidebar Admin Control Plane).
* **Both Wager Prize Schedules Preserved:**
  * **Shuffle Top 15 ($5,000.00):** `$1,800 / $1,200 / $800 / $450 / $200 / $150 / $90 / $80 / $70 / $60 / $20 × 5` (plus your active Dec 15–Dec 22 window and Nov 24–Dec 1 archive).
  * **EmpireDrop Top 10 ($2,000.00):** `$1,000 / $450 / $200 / $125 / $75 / $50 / $25 / $25 / $25 / $25` for `2000-code-red-leaderboard-7582tql1zt` (Nov 30–Dec 30, 2026), automatically adopted on fresh start and on upgrading an unconfigured `data/state.json` without ever overwriting explicit admin edits.
* **Fast Automatic Updates & Fixed Shuffle Sync:**
  * Serialized Shuffle API requests (`shuffle_lock`) + 15s history startup yield so historical backfill never collides with live standings.
  * Automatic 45-second timeout fallback on slow live Shuffle responses, 45-second live polling cadence (`SHUFFLE_POLL_SECONDS`), 15-second cold-start recovery, instant manual refresh, and fast conditional `ETag`/`304` browser auto-sync (12s normal / 3s when loading or delayed; 10s / 2s in Admin).
* **Working Admin Credentials:** Preserves `gingrsnaps` login, fixes localhost HTTP cookie drops, self-heals broken v2 placeholders, and includes `python wager_backend.py --reset-password`.

---

# RedHunllef Wager Race — v3 Ground-Up FAANG Overhaul

Release **2026.12.19-v3-faang**. Complete visual, interactive, and admin control-plane overhaul featuring:

* **FAANG Visual Identity & Multi-Theme Engine:** Purged 38 KB of legacy/boss CSS and rebuilt on a clean token architecture with instant **Obsidian Dark**, **OLED Black**, and **Clean Light** themes, frosted-glass navigation, subtle hero dot-grid texture, custom SVG partner marks, and tabular numeric precision.
* **Live Kick Broadcast Theater Bar:** Surfaces live Kick stream title, viewer count, and category (previously discarded) with an opt-in embedded Kick stream preview drawer.
* **Financial-Grade Leaderboard:** Asymmetric elevated Top-3 podium with live `#1` lead and gap callouts, order-book wager depth bars on every table row, animated **Race Progress Scrubber Bar** with a **Final 24h Sprint** highlight, **Pin/Watch Position** mode (updates browser tab title), **1-Click Copy Code: RED**, and an in-browser **1200×630 PNG Shareable Rank Card** generator.
* **Interactive Shuffle RTP & Wager Simulator:** Select any target rank (`#1`–`#15`), choose an RTP tier (`100%` / `50%` / `10%`), and calculate the exact weighted & raw wager needed plus effective prize cashback %.
* **`⌘K` / `Ctrl+K` Command Palette:** Instant keyboard navigation across providers, search, simulator, theme, timezone (`ET` ↔ Local), history, and admin.
* **Multi-Provider Race History & All-Time Hall of Fame:** `/history` now includes an Archive Highlights KPI strip plus a provider switcher for both **Shuffle** and sanitized **EmpireDrop** completed races, live filtering, and CSV export.
* **Nicer, Simplified Admin Control Plane:** Redesigned into a Stripe/Linear-style left sidebar workspace with grouped navigation (`Dashboard`, `Shuffle`, `EmpireDrop`, `System`), **1-click Shuffle & EmpireDrop prize pool presets**, **1-click Copy Discord Winners Recap**, **EmpireDrop CSV settlement export**, optional **Discord Webhook announcements**, and a sleek Sign-in screen with password show/hide toggle.
* **Fixed & Self-Healing Admin Credentials:** Preserves your working `gingrsnaps` login out of the box, fixes localhost HTTP cookie drops when `PORT` is set, supports `RESET_BOOTSTRAP_PASSWORD=1` and `python wager_backend.py --reset-password`, and automatically heals stale v2 placeholder hashes without touching any race data.
* **Accuracy & Performance:** Keep-alive HTTP connection pooling for EmpireDrop, multi-heuristic Shuffle mid-cycle anomaly guard (blocks sudden zero-record wipeouts and >35% mid-race drops), conditional `ETag`/`304` on `/history-state`, plus `Dockerfile`, `docker-compose.yml`, and GitHub Actions CI.

## Quick Launch & Security Reminder

```bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python wager_backend.py
```

* **Localhost Admin Login:** Visit `http://localhost:8080/admin` and sign in with your existing `gingrsnaps` credentials from `private/settings.json`. To change or recover your password at any time from terminal without losing data, run `python wager_backend.py --reset-password`.
* **Production Security Tip:** Your existing `private/settings.json` and `private/admin_store.seed.json` are included so local startup works immediately. Before pushing to a **public** GitHub repository, rotate your API keys and move them into DigitalOcean App Platform encrypted environment variables (`SECRET_KEY`, `ADMIN_BOOTSTRAP_PASS`, `SHUFFLE_API_KEY`, `KICK_CLIENT_ID`, `KICK_CLIENT_SECRET`, `EMPIREDROP_PUBLIC_KEY`, `EMPIREDROP_PRIVATE_KEY`, `DISCORD_WEBHOOK_URL`) using `private/settings.example.json` as reference.

---

# RedHunllef Wager Race

Release **2026.12.02-shuffle-manual-history**. A single Python application with JSON storage, independent Shuffle and EmpireDrop leaderboards, and a verified race editor.

## Uniform interface overhaul

Shuffle and EmpireDrop now share the same race-summary card, four-part countdown, prominent USD prize pool, provider toolbar, compact connection status, podium, and leaderboard table. Both pages use one shared countdown renderer and one local one-second tick. Provider-specific wagers, schedules, rewards, and IDs stay independent.

The public page, history, sign-in, and six admin sections share colors, typography, panel spacing, controls, and responsive widths. Admin now has clearer section names and direct links to each task, comparable provider summaries, readable forms, and local EmpireDrop player/name-ID search. Connection warnings show the actual available diagnostic information.

This release is an interface and browser-efficiency update. It adds no production dependencies, changes no provider fetch cadence, and requires no data, prize, or date reset. See docs/INTERFACE_OVERHAUL.md for the component and workflow details.

## EmpireDrop user IDs in admin

Admin → EmpireDrop now shows each player's full EmpireDrop user ID below their name in published standings, the validation preview, and saved race history. **Copy ID** copies that exact value. The ID comes from the provider's `user.hash_id` field and is retained as `provider_id` in the saved snapshot. It distinguishes players even when the provider masks their names identically.

Already saved IDs become visible immediately after updating. Older rows without a saved ID show **ID not available**; a later verified provider response can supply it for the current race. History never invents missing IDs. Existing snapshots and full private recovery retain the IDs through restart and restore.

Public standings keep masked names and their separate opaque row identifiers. These admin IDs do not change schedules, prizes, provider selection, or refresh intervals. See docs/ADMIN_USER_IDS.md for the display and recovery behavior.

## The EmpireDrop race in this release

The current Red race is [2000-code-red-leaderboard-7582tql1zt](https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt).

An authorized read-only check confirmed a WAGER/RANKING race with native USD totals, 10 positions, and a 300-second provider cache. It returned eight participants at the recorded check; that count is a point-in-time observation, not bundled live standings.

| Boundary | Eastern time | API / stored value |
|---|---|---|
| Start | November 30, 2026, 3 PM EST | 1796068800 |
| Last included second | December 30, 2026, 6:59:59 PM EST | 1798675199 |
| Website closing cutoff | December 30, 2026, 7 PM EST | 1798675200 |

The current period is a selected custom race. The monthly 28th at 6 PM Eastern template remains available for future races, and requires a matching provider race before publication. The application never labels the new race's wagers as November 28–December 28 totals.

## Updating an existing site

Use **RedHunllef_Uniform_UI_Overhaul_Update.zip**. It contains every immutable application file, but no live data or private configuration.

1. Download a private recovery checkpoint in Admin → Settings and retain a rollback copy.
2. Extract the update into a clean application folder. Stop the old process, copy its current data/, private/, root settings.json, and integrations.json into the new folder, and keep the same deployment environment settings. Retain the previous folder as a rollback copy. A clean folder also prevents retired files from older releases being carried forward.
3. Install requirements, validate the release, and launch:

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python wager_backend.py
~~~

Untouched old automatic/monthly defaults migrate once to the verified current race. Deliberate custom schedules, explicit source selections, and prior schedule/source edits are preserved. If such a choice is retained, open EmpireDrop, choose **Use current Red race**, validate, and publish. That is one combined source-and-calendar publication, not separate saves.

**RedHunllef_Uniform_UI_Overhaul_Full_Project.zip** also contains the existing private configuration and account seed for a new installation. It contains no runtime data/state.json. For a new instance with existing progress, place a current recovery export at private/recovery.seed.json before first startup. Existing live state always takes precedence over seeds.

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
| Current EmpireDrop race | Nov 30, 3 PM ET → Dec 30, 7 PM ET |
| Future EmpireDrop monthly template | 28th at 6 PM ET → next 28th at 6 PM ET |
| Wager currency | USD |
| Public saved-data polling | 90 seconds |
| Shuffle provider baseline | 90 seconds |
| Current EmpireDrop upstream interval | 300 seconds, as advertised by the provider |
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

Confirmed EmpireDrop snapshots are archived before a period/source replacement. History retains up to 24 distinct periods/sources with their USD/FX provenance and last confirmed rows. These are labeled last confirmed, not provider-certified final settlement. History survives restart and is included in private recovery exports.

Shuffle dates are always manual. Saving a Tuesday-to-Tuesday range, passing its cutoff, restarting, or restoring a backup never advances it. Legacy recurrence flags are retired while keeping the saved start/end, overrides, snapshots, and archives. The migration preserves valid historical dates as well. Publishing a different period explicitly archives the old race before selecting the new one.

Accounts, password hashes, signing material, credentials, and inactive legacy records are retained. Boss and arcade routes, workers, templates, and assets remain absent.

The included hosting spec still uses local JSON. A host that replaces its local filesystem needs a current recovery seed or a durable state path on replacement. See UPDATE.md for safe deployment and rollback; this application update does not provision external hosting storage.

## Validation

See VALIDATION.md for executed checks and live-test limits.

~~~bash
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs tests/test_admin_uniform.cjs tests/test_admin_top15_frontend.cjs tests/test_admin_schedule_frontend.cjs tests/test_history_frontend.cjs
~~~

The optional browser suite uses tests/serve_ui_fixture.py and tests/test_ui_browser.cjs with Playwright/Chromium as development tools. They are not production dependencies. Synthetic fixtures never include real provider credentials or modify production state.

