# Independent schedules and safe publication

## Current EmpireDrop race: use the verified custom window

The recommended current source is [2000-code-red-leaderboard-7582tql1zt](https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt). Its verified provider dates differ from the old November 28–December 28 monthly default:

| Admin field | Current race value |
|---|---|
| Mode | **Custom** |
| Start, Eastern | **November 30, 2026, 3:00 PM EST** |
| End/countdown cutoff, Eastern | **December 30, 2026, 7:00 PM EST** |
| Start/end Unix timestamps | `1796068800` / `1798675200` |

The provider's final included second is **December 30 at 6:59:59 PM EST**. The website uses the equivalent exclusive cutoff, **7 PM EST**. The old 28th-at-6-PM schedule does not describe this race, so the application must not assign those dates to its wagers. See the [dated verification record](EMPIREDROP_VERIFIED_RACE_20261201.json) and [API contract](EMPIREDROP_API_CONTRACT.md); the official reference is [EmpireDrop's developer portal](https://developers.empiredrop.com/).

The current source reports native USD, ten ranking positions and a 300-second provider cache. Eight players were returned in the December 1 observation; that count can change. The provider's ranking capacity is independent of Shuffle's Top 15.

## Admin workflow

1. Open **Admin → EmpireDrop** and prepare the source link and dates. The current-race shortcut prepares the verified custom window; it does not publish by itself.
2. **Validate** the draft. Review the provider name, source, both periods, USD ranking and capacity. If the dates differ, use the provider dates or choose a matching race, then validate again.
3. **Publish** the validated draft. Source, dates and the reviewed snapshot are committed together. The public countdown and admin published summary then read the same saved period.

Validation leaves the published selection unchanged. A validation token expires after five minutes and is tied to the administrator session and reviewed connection/selection. A conflicting edit requires another validation. A custom selection remains fixed across restarts and after its end; selecting the next race is an explicit admin action.

## Monthly is the future recurring template

The monthly template remains **the 28th at 6 PM Eastern → the next 28th at 6 PM Eastern**, calculated in `America/New_York`. It uses calendar months rather than a fixed 30-day duration and preserves the local hour through daylight saving changes.

Preparing the monthly template fills a draft for the current monthly period. It must still match an actual provider race before publication. Monthly mode advances the local calendar automatically; it does not change dates or create races at EmpireDrop. Automatic selection can find the next compatible running race. A pinned slug must match each new period, or the next race must be selected and verified. The current November 30–December 30 custom race is not silently re-anchored to the 28th.

## Shuffle remains Tuesday at 6 PM Eastern

Shuffle uses independent Tuesday-to-Tuesday windows. On **December 1, 2026 before 6 PM EST**, the period is **November 24 at 6 PM → December 1 at 6 PM**. At the cutoff it advances to **December 1 at 6 PM → December 8 at 6 PM**, preserving the completed race first.

**Use current Tuesday week** prepares the server's current Eastern week. Saving a valid Tuesday-to-Tuesday week enables weekly rollover; other custom periods remain manual. Shuffle changes and backup restoration do not alter EmpireDrop's source or calendar.

The baseline refresh/public poll remains 90 seconds, countdowns tick each second, placement arrows keep their 45-second duration, and admin provider status polling remains 15 seconds. EmpireDrop also honors its provider cache: the verified current race supplies a 300-second budget, with longer retries when required.

## Conservative migration, history and recovery

The one-time `empiredrop_verified_race_20261201` migration adopts the verified source/window only for untouched obsolete defaults with no explicit source or recorded EmpireDrop schedule/source edit. Eligible cases are a missing schedule, the default monthly template, the obsolete weekly mode, or the known unedited November 28–December 28 fixed interval. Explicit sources—including external configuration—unrelated custom dates and custom monthly anchors remain intact.

Both adoption and preservation decisions record the previous selection and dates. Existing saved state is backed up before migration. The marker prevents repeated changes, so a later intentional monthly reset or custom edit survives restart. The earlier Shuffle migration still repairs only its known obsolete bundled intervals.

Prior confirmed EmpireDrop snapshots are archived before source/period replacement, including an unsuccessful first check of a new period. If the server was offline during a monthly cutoff, startup archives the previous confirmed scope before the next request. Up to 24 distinct period-and-slug records are retained with rows, date/source metadata and currency provenance. Repeated checks do not create duplicate entries, and history-only work does not change the settings revision.

Recovery exports include the current EmpireDrop snapshot and its archive, saved independent calendars, account data and inert retired gameplay records. Restoring preserves the saved source and scope; malformed historical material stays outside active standings. These archived results are **last confirmed standings**, not a claim that final winners were verified. Boss battle remains removed.

## Prize terms follow the selected race

The current pool is $2,000 USD. Its optional ten-place reward schedule is saved with the selected source and exact dates. Changing the editor's source or dates clears carried-over draft prize terms; a new period does not inherit an old allocation. A configured allocation must total its pool before the combined publication succeeds.
