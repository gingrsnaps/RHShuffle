# 2026.11.29 — Provider calendar correction

- Shuffle corrected to Nov 24–Dec 1, 2026, Tuesday 6 PM EST boundaries with automatic weekly rollover and local recovery checkpoints.
- EmpireDrop changed from erroneous weekly/custom default to monthly, 28th-to-28th, 6 PM Eastern with DST-safe calendar arithmetic.
- Admin and public views use the same independent EmpireDrop saved schedule; live admin status also refreshes the displayed period.
- Corrected configuration, bundled state, and admin seed in sync; older known August default windows are migrated without replacing other administrator schedules.
- Community Boss remains removed; dual-provider design and credentials unchanged.

# RedHunllef Dual-Provider Stability Release — 2026-11-29

- Permanently removed all active Community Boss / RedPoints routes, imports, frontend templates, scripts, styles, and workers.
- Preserved existing legacy gameplay data under inert `retired_gameplay` for safe migration without runtime dependence.
- Focused the public site on the independent Shuffle and EmpireDrop Top 15 tabs; red/charcoal responsive design.
- Kept independent sponsor links and EmpireDrop referral `red`.
- Kept the exact EmpireDrop Nov 28 2026 6 PM EST — Dec 28 2026 6 PM EST local schedule, with isolated save form.
- Integrated **official EmpireDrop Partner Public API v2.0.1**, based on user's saved `openapi.yaml`: partner races list and `/races/{slug}`; X-Public-Key + X-Private-Key; `ranking[].total` minor units, race-type and date validation.
- Added explicit race slug selection and exact-window automatic discovery; reject ambiguous or mismatched provider race windows.
- Added provider cache-duration-aware checks (90-second baseline, longer when directed by provider).
- Added 45-second placement movement indicators keyed to stable opaque per-race identities.
- Hardened independent refresh, admin connection testing, persisted settings, diagnostic messages and stale snapshot handling.
- Added synthetic official-API HTTP fixture tests, timestamps, duplicate-player validation, and frontend checks.
- Updated docs and removed obsolete gameplay screenshots/test assets.

No live provider requests are made by unit tests. Actual affiliate-key authorization/race ownership must be verified in production.

## 2026-11-29 · EmpireDrop restored + admin countdown + USD

- Restored the documented deprecated EmpireDrop affiliate API for exact administrator-selected date windows, while retaining the modern slug-based endpoint for manually selected provider races. Deprecated endpoint remains a compatibility fallback and can be removed by the provider.
- Kept independent Shuffle Tuesday-to-Tuesday and EmpireDrop 28th-to-28th monthly schedules; no Community Boss or RedPoints runtime.
- Replaced EmpireDrop's static monthly clock label with a real days/hours/minutes/seconds countdown; updates every second without extra API calls.
- Both tab hero titles and header branding read exactly `RedHunllef Wager Race`.
- Always display verified wagering values as USD. EUR amounts are converted from minor units using a dated Frankfurter EUR→USD reference rate (cached up to 12 hours, with a limited 7-day outage fallback). A missing rate blocks re-labelling rather than inventing USD totals.
- Added explicit EmpireDrop race discovery and admin diagnostics for source type, selected slug, currency provenance and status; monthly reset button and Shuffle current-week reset button (both require saving afterward).
- Preserved saved results after failed requests, kept provider refresh baseline at 90 seconds (longer when provider cache/rate-limit requires it), and retained 45-second placement indicators.
- Retained previously saved user/account/application data, and added mock-based API, FX, JavaScript and schedule tests.
