# Changes — 2026.12.01-verified-race-publish

## EmpireDrop data and dates

- Select the current Red race, `2000-code-red-leaderboard-7582tql1zt`, using the supported affiliate-partner detail API.
- Set untouched default installations to its verified current window: November 30, 2026, 3 PM Eastern through the December 30, 2026, 7 PM Eastern exclusive cutoff. The API's last included second is December 30 at 6:59:59 PM Eastern.
- Retain the monthly 28th-at-6-PM template for future matching provider races. Do not relabel this race's totals with the old November 28–December 28 calendar.
- Migrate known obsolete defaults once, record the prior configuration, and create a recovery copy. Preserve deliberate administrator source/date choices and explicit deployment selections.
- Keep current detail and discovery response schemas distinct. Read integer minor-unit totals and their actual units; native USD requires no FX request.
- Use provider ranking capacity instead of a fixed fifteen-place EmpireDrop board. The verified current race has ten positions; the captured response had eight participants.
- Keep the supported maximum capacity consistent across parsing, persistence, recovery, and presentation.

## One verified publication

- Accept an official race link or slug in the same draft as its calendar.
- Validate the submitted draft, including fields that have not yet been saved.
- Show website/provider dates together when they differ. Adopting provider dates changes the draft and requires validation before publication.
- Atomically publish the reviewed source, dates, and initial confirmed USD snapshot. A failed or conflicting request leaves the saved race intact.
- Scope each five-minute validation ticket to its administrator, source credentials, and published configuration. Reject expired, replayed, stale, or conflicting publication attempts.
- Reuse the provider response during its advertised cache period when repeating the same inspection. Publishing a verified ticket does not fetch the same data again.
- Retire old separate source/date write routes with a clear stale-editor response instead of allowing an unverified partial change.

## Readable administration

- Organize EmpireDrop into Published race, Race link & schedule, and Standings & history.
- Put connection details and credentials in secondary sections.
- Show successful response time, next provider check, actual provider cache, USD provenance, and what happens after the period ends.
- Preserve unsaved work after validation errors, rejected requests, and concurrent changes. Freeze submitted fields while an operation is running.
- Update the published summary, edit token, and standings inline after publication.
- Keep a separate unfinished race draft when credentials are saved.
- Refresh Shuffle and Overview summary cards from the current saved-status feed.
- Resolve “Use current Tuesday week” on the server when clicked, so a page left open across rollover cannot reset to a stale week.
- Keep custom “Start now” secondary and explain its recurrence behavior. Preserve partial-day duration when preparing a subsequent custom period.

## Public display

- Keep both titles exactly **RedHunllef Wager Race**.
- Support a direct EmpireDrop link using `?provider=empiredrop#leaderboard`.
- Display only the provider's actual ranking capacity, including unfilled places.
- Keep the countdown active for the published dates; describe custom periods accurately.
- Show connection notices above either provider panel.
- Separate the official race destination from the generic referral link.
- Explain the difference between 90-second website polling and the current 300-second provider cache.
- Preserve the existing crimson/charcoal style and improve table, form, and card readability on desktop and mobile.

## Durable saves and recovery

- Archive confirmed EmpireDrop snapshots before a source/period change, rollover, or first failed check for a new period.
- Archive a completed confirmed period during startup after an offline cutoff, before the next provider request.
- Retain up to 24 distinct period/source snapshots with dates, last-confirmed rows, source currency, and conversion provenance.
- Include current and historical EmpireDrop data in full recovery. Preserve malformed historical material inert rather than publishing it as verified standings.
- Preserve the explicit Shuffle weekly/custom recurrence flag in settings backups and restore it correctly.
- Keep existing state authoritative over seeds. Keep settings revision checks, atomic JSON replacement, and stale in-flight response rejection.

## Preserved behavior

- Shuffle remains Tuesday 6 PM Eastern through the following Tuesday 6 PM Eastern, including the November 24–December 1 reference week.
- Public polling and Shuffle's baseline remain 90 seconds. Countdown ticks remain one second; placement arrows remain 45 seconds; EmpireDrop admin status reads remain 15 seconds.
- Provider cache and retry deadlines continue to govern upstream calls.
- USD presentation, existing credential/account arrangements, original logo, single Python launch, and JSON storage remain in place.
- Boss and arcade routes, workers, templates, and assets remain removed. Inactive recovery records remain preserved.

## Delivery

The Update ZIP includes all immutable application files and excludes private configuration and runtime state. The Full Project ZIP adds the unchanged configuration/account seed for a new installation. The Code Blocks ZIP contains every text source plus a combined document; binary logo assets are in the project ZIPs.

See VALIDATION.md for executed checks and the distinction between provider-response verification, synthetic tests, and direct live connectivity.
