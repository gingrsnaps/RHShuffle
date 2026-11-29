# Dual-provider calendar correction — November 29, 2026

## Shuffle weekly window

The shipped Shuffle race is **Nov 24, 2026, 6 PM EST → Dec 1, 2026, 6 PM EST**. Its weekly Tue 6 PM Eastern schedule automatically rolls forward after cutoff, clearing race-specific overrides while backing up the previous snapshot. The separate history worker continues tracking completed Tuesday-to-Tuesday periods.

## EmpireDrop monthly window

The shipped EmpireDrop schedule uses **monthly** mode, anchored to the **28th at 6 PM America/New_York**. On Nov 29, 2026 the effective period is **Nov 28, 2026 6 PM EST → Dec 28, 2026 6 PM EST**. It automatically moves to Dec 28 → Jan 28 after the monthly cutoff. Calendar months, not fixed-duration seconds, are used, including daylight-saving transitions.

The admin form saves `empiredrop_race` independently. Both private admin status and the public `/public-state` projection compute dates from that same persisted record. Saving a Custom window will stop monthly rolling until Monthly is selected again. Referral code is `red`.

**Important provider constraint:** EmpireDrop Partner Public API v2.0.1 uses `/api/v1/affiliate-partner/races/{slug}`. Each provider race has its own authoritative start/end timestamps; local calendar settings do not create or change an EmpireDrop race. When an official race slug has different dates, this build shows an explicit mismatch instead of pretending those wager totals belong to the configured dates. A slug may need updating when the monthly race changes.

## Existing-state migration

Only two known stale bundled Shuffle intervals (Aug 4–11 and Aug 18–25, 2026) are corrected automatically. Other custom Shuffle windows are retained. An EmpireDrop Custom window matching exactly Nov 28–Dec 28 is upgraded to Monthly mode; arbitrary custom dates are retained. Existing account hashes, keys, snapshots, and archived gameplay records are preserved, with a `data/recovery/` checkpoint before rewriting the state. Production systems using ephemeral storage still require durable storage or external backups.
