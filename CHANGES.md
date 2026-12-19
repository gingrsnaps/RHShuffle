# Changes — 2026.12.19-v3-clean

- **Removed calculator completely:** Stripped the Shuffle RTP & Target-Rank Wager Simulator from `templates/index.html`, `static/dual-modern.css`, and `static/v3-experience.js`; kept V3's clean layout (without the extra V4 KPI strip).
- **Preserved exact wager prizes for both providers:** Seeded exact Shuffle Top-15 prizes ($5,000.00) and exact EmpireDrop Top-10 prizes ($1,000 / $450 / $200 / $125 / $75 / $50 / $25 × 4 = $2,000.00) in `private/admin_store.seed.json`, `private/settings.json`, `private/settings.example.json`, and Admin presets, with automatic non-destructive upgrade adoption in `storage.py`.
- **Retained all V4 stability & speed fixes:** Verified JS syntax across all 11 static scripts, `shuffle_lock` + 15s history startup yield, 45s timeout fallback, 45s live cadence, 15s cold-start retry, instant manual refresh, exact Shuffle health diagnostics, and fast conditional `ETag`/`304` browser auto-sync (12s / 3s).

---

# Changes — 2026.12.19-v3-faang

## Ground-Up Public FAANG Overhaul
- Purged dead boss/gaming CSS and competing `:root` overrides from `static/style.css`; rebuilt `static/design-system.css`, `static/dual-modern.css`, and `static/history.css` with three instant themes (`Obsidian`, `OLED`, `Light`).
- Added live **Kick Broadcast Theater Bar** (rendering stream title, viewers, category, and opt-in Kick player drawer) using `category` now forwarded by `runtime.public()`.
- Added **Race Progress Scrubber Bars** with Final 24h Sprint highlights, **Copy Code: RED** pill, elevated asymmetric Top-3 podium with live lead/gap deltas, and order-book volume depth bars across table rows.
- Added **Interactive Shuffle RTP & Wager Simulator**, **`⌘K` / `Ctrl+K` Command Palette**, **Find My Rank + Next-Tier Gap Banner**, **Timezone Switcher (ET ↔ Local)**, **Watch/Pin Position** mode, and **HTML5 Canvas PNG Rank Card** exporter in `static/v3-experience.js`.
- Upgraded `/history` with an **All-Time Hall of Fame** summary strip, sanitized **EmpireDrop Public Archive** tab (`/api/v1/history/empiredrop`), live search filter, and CSV export.

## Simplified Admin Control Plane & Fixed Credentials
- Redesigned `/admin` into a clean Stripe/Linear-style left sidebar layout with grouped sections, calmer spacing, and collapsed diagnostics (`templates/admin.html`, `static/admin-modern.css`).
- Added 1-click **Shuffle Top-15 Prize Presets**, **EmpireDrop Top-10 Split Presets**, **Copy Discord Winners Recap**, **EmpireDrop Settlement CSV Export** (`/admin/empiredrop/export.csv`), optional **Discord Webhook Announcements** (`/admin/discord/post`), and password Show/Hide toggle on `/admin/login` (`static/admin-v3.js`).
- Fixed admin credential issues: preserved working `private/settings.json` & `private/admin_store.seed.json`, fixed localhost HTTP session cookie handling when `PORT` is set, implemented `RESET_BOOTSTRAP_PASSWORD=1` / `repair_bootstrap_login_on_upgrade` self-healing in `storage.py`, and added `python wager_backend.py --reset-password`.

## Accuracy, Speed & DevOps
- Added keep-alive `requests.Session()` pooling in `empiredrop.py` (preserving unit test `requests.get` mock compatibility).
- Expanded Shuffle mid-cycle anomaly guard in `runtime.py` to block both zero-record wipeouts and catastrophic >35% mid-race wager regressions.
- Added `ETag`/`304` on `/history-state`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, and `tests/test_v3_overhaul.py`.

---

# Changes — 2026.12.02-shuffle-manual-history

## Shuffle dates remain under admin control

- Remove automatic Tuesday rollover from runtime synchronization. Ended races stay selected until a reviewed manual save chooses another period.
- Stop enabling recurrence when saved dates happen to match a Tuesday week. Retire legacy weekly flags without moving valid saved dates or clearing results and overrides.
- Preserve exact dates when importing older backups. Keep the prior migration evidence and automatic recovery copy.
- Show published dates beside the editor, keep unconfirmed reviews visibly unpublished, and make Discard draft return to the published configuration.
- Prevent a slow current-week shortcut response from replacing newer date edits. All shortcuts prepare drafts only.

## Shuffle top 15 in administration

- Default the Players page to Top 15 and add current standings to Shuffle status.
- Display all 15 rank positions in an unfiltered Top 15 view. Unfilled positions are explicit placeholders without account names, wager totals, edit actions, or CSV records.
- Show qualifying-player counts, source-record counts, exact Eastern dates, and last confirmation. Keep full-name copy controls, adjustments, all-player search, and exports.
- Preserve the existing 90-second page and Shuffle provider cadence.

## Completed-race history

- Use exact-period saved snapshots while provider confirmation is pending, retaining them on provider errors.
- Include completed custom date ranges alongside nonoverlapping calendar history, with up to four recent periods.
- Keep the correct period's saved prizes and adjustments. Label provisional snapshots clearly and retain public username masking.
- Coordinate history workers across processes and support the one-to-four-period history navigation in both HTML and automatic updates.

## Previous release

### 2026.12.01-uniform-interface

## Uniform public and admin design

- Use shared countdown and podium templates for both public providers.
- Match countdown sizing, prize-pool prominence, date text, capacity labels, toolbar, compact status, podium spacing, and native table columns.
- Remove the extra EmpireDrop-only heading and normal-success banner that pushed its board lower on the page.
- Use the same shared typography, panels, controls, spacing, header and footer on public races, history, sign-in, and administration.
- Keep mobile dates and task text readable, equalize sponsor cards, and wrap narrow table content without page-wide horizontal scrolling.
- Give all six admin routes clear task names and native jumps to relevant sections.
- Align the Overview provider cards, with published dates, pool, participants, last successful response and task actions.
- Add local EmpireDrop name/user-ID search with truthful result counts, without mutating records or drafts.
- Make Shuffle Copy name controls explicit and fix the double-escaped Review & save settings label.
- Correct duplicate sticky-header anchor offsets and measure wrapped navigation so anchored sections stay visible.
- Keep the currently selected provider when using the public Leaderboard navigation link.

## Browser efficiency and stability

- Share one one-second countdown tick rather than running a second EmpireDrop timer.
- Keep the server-aligned countdown offset consistent on normal ticks, provider-tab switches, and visibility changes.
- Cache clock element references and avoid rewriting unchanged digits, ARIA labels, status classes, and formatted dates.
- Display unconfirmed wagers as an em dash; confirmed zero wagers still show $0.00.
- Preserve the existing 90-second public feed, conditional ETag responses, provider scheduling, last confirmed snapshots, draft conflicts and atomic publication.
- Add behavioral clock and local-search checks. Backend provider/storage modules are unchanged from the preceding user-ID release.

## Included from earlier releases

## Added EmpireDrop user IDs

- Show the full provider `user.hash_id` beneath each player name in protected current standings, the validation preview, and saved race history.
- Add a Copy ID action with accessible feedback. Long IDs wrap on smaller screens; unavailable clipboard access leaves the ID selectable.
- Preserve keyboard focus and selected ID text when background polling returns unchanged standings.
- Keep missing legacy IDs explicit as ID not available. Never substitute a username, Steam ID, row number, or public opaque identifier.
- Expose the existing saved `provider_id` through protected status, preview, and history projections. Current IDs and historical IDs survive restart and full recovery.
- Preserve public masking and the separate public row IDs used by placement arrows.
- Retain the prior prize editor, admin layout, schedules, refresh intervals, accounts, and configuration. This focused update adds no production dependencies or storage migration.

## Included from the prior prize/admin release

## Corrected missing EmpireDrop prizes

- Restored the user-confirmed $2,000.00 USD pool for the current November 30–December 30 race, independent of whether the next provider fetch has completed.
- Replaced the incorrect “No announced prize schedule” presentation with a real public pool summary and official payout-details link.
- Added editable USD rewards for places 1–10 to the same reviewed source/calendar draft.
- Added live allocated/remaining totals and an explicit action to use the reward total as the pool.
- Require ten complete nonnegative values, including explicit zero for unpaid places, and an exact match to the announced pool when configuring rewards. Leaving every reward blank retains a pool-only announcement.
- Show configured place rewards on the public podium and table. Use provider place, not re-enumerated row position, for award mapping; explain shared places.
- Preserve the distinction between unannounced and $0.00. Do not derive a dollar payout schedule from provider amounts in its default currency.

## Admin screenshot improvements

- Wider desktop working area with substantially less empty header space.
- Compact navigation and healthy-status summary; warnings remain visible.
- Editor beside the published-race summary and standings on wide screens, with a readable single-column mobile layout.
- Prominent pool and participant summary alongside dates and connection status.
- Long source URLs wrap within the layout.
- Ten labeled reward fields, allocation feedback, clear validation/publication state, and fewer duplicate actions.
- Source/date changes clear carried-over draft prizes; the current-race shortcut restores only the known pool.

## Reliability and persistence

- Prize terms are validated before publication and captured in the review ticket. Unreviewed POST fields cannot replace them.
- Pool or reward edits invalidate old settings tokens and register in recovery checkpoint status.
- Source, dates, prize settings, and initial verified standings commit atomically.
- Prize metadata is bound to the exact source slug and period. A different race or monthly window cannot silently inherit it.
- Public and admin summaries read one coherent settings snapshot, fixing a concurrent-read defect that could combine old rows with a newer source link.
- Current and historical prize settings survive restart and full recovery. Old records retain their own terms instead of receiving today's configuration.
- Malformed optional legacy prize metadata is preserved inert without discarding valid wager standings.
- A failed first provider check can show the configured pool without fabricating confirmed standings or a success timestamp.
- Invalid or incomplete money fields fail before an unnecessary provider request.

## Preserved

- EmpireDrop: November 30, 2026, 3 PM Eastern → December 30, 2026, 7 PM Eastern.
- Shuffle: Tuesday 6 PM Eastern → following Tuesday 6 PM Eastern.
- Public polling 90 seconds, current EmpireDrop provider cache 300 seconds, countdown ticks one second, placement arrows 45 seconds, EmpireDrop admin status 15 seconds.
- Both public titles remain RedHunllef Wager Race.
- Shuffle's existing fifteen-place rewards, standings, and settings remain independent.
- Existing accounts, credentials, signing material, JSON storage, and single Python launch remain intact.
- Boss and arcade routes/assets/workers remain removed; inactive recovery material remains preserved.

See VALIDATION.md for executed checks. The package includes complete application files, the current contract, update/recovery instructions, and all test sources.
