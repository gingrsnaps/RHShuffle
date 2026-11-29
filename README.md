# RedHunllef · Dual-Provider Stability Release

Release `2026.11.29-empiredrop-restored-usd-countdown` · Origin: `gingrsnaps/RHShuffle` with the more recent independent EmpireDrop date fixes from the supplied source ZIP.

**One command:** `python wager_backend.py`. Only two wager leaderboards (Shuffle and EmpireDrop) and their administration run. Community Boss and RedPoints gameplay routes, workers, templates, and assets have been retired. Existing older gameplay records are archived inertly in `data/state.json` under `retired_gameplay` for data-loss prevention; the site never reads or updates them.

## Start

```bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
python wager_backend.py
```

Open `http://localhost:8080`. Admin: `/admin`; direct tabs `/admin?tab=shuffle` and `/admin?tab=empiredrop`. No auxiliary database, games worker, or second Python process. Frontend tests: `node --test tests/test_*.cjs`.

## Shuffle

- Its own race schedule, weighted wagers, prizes, up to 15 paid places, full-username admin view and weekly history.
- Automatic 90-second provider checks, server-derived next-check time and 45-second placement arrows.
- Source errors retain previously verified standings. Credential details are server-side.

## Shuffle schedule

Shuffle is configured for **November 24, 2026, 6:00 PM EST → December 1, 2026, 6:00 PM EST**. This Tuesday 6 PM Eastern weekly race rolls forward automatically after each cutoff, preserving archived rankings and backups. EmpireDrop uses its separate monthly schedule and cannot change Shuffle dates.

## EmpireDrop

- Referral: `red` · `https://empiredrop.com/c/red`.
- Its own **monthly** race schedule, 28th at 6 PM Eastern to next 28th at 6 PM Eastern. The initial window (Nov 28–Dec 28, 2026) is **November 28, 2026, 6:00 PM EST → December 28, 2026, 6:00 PM EST**.
- Its own Top 15, protected provider-name admin view, API configuration, connection test and diagnostic panel.
- API checks have a 90-second baseline, increasing to the provider cache duration. Failed checks retain the last confirmed snapshot, and manual checks are rate-limited.
- Only official HTTPS `empiredrop.com` hosts are accepted. No provider redirect is followed with credentials.
- The supplied **EmpireDrop Partner Public API v2.0.1 OpenAPI specification** was recovered and implemented: `GET https://api.empiredrop.com/api/v1/affiliate-partner/races` (running races), then `GET .../races/{slug}` (ranking). Authentication: `X-Public-Key`, `X-Private-Key`.
- **Restored the earlier date-range feed:** with an empty official slug, the application uses the documented (deprecated) `GET /api/v1/race/affiliates/{publicKey}?start_timestamp=...&end_timestamp=...` endpoint and `X-Private-Key`. It requests the saved monthly window exactly, with no misleading slug match. This legacy endpoint can eventually be discontinued by EmpireDrop; a protected running-races discovery button helps transition to a new slug-based race.
- **Modern alternative:** choose a specific race slug in EmpireDrop Admin, then `GET /api/v1/affiliate-partner/races/{slug}` uses both API-key headers. Only `WAGER` + `RANKING` races are accepted, and the provider's race dates must match to avoid showing the wrong window.
- The public EmpireDrop countdown now displays days, hours, minutes and seconds with 1-second local timer updates. Both provider page headings always say **RedHunllef Wager Race**.
- All displayed wagering totals use **USD**, including converted EUR results. Conversion uses a dated EUR→USD reference rate from Frankfurter (fixed HTTPS endpoint, no affiliate keys transmitted); both the original currency and rate are recorded. Conversion is unavailable rather than misrepresented if no verified rate can be obtained. Currency reference updates are independent of the 90-second provider worker.
- The admin menu includes **Reset monthly** and **Reset Shuffle current week** draft buttons; saving remains explicit. The EmpireDrop panel can list currently running official races and let the admin choose a slug.
- The provider may anonymize player names even for its authenticated partner API. Public names are masked again; admin cannot recover details missing from the API.
- The provider caches rankings for `race.cache_duration` seconds (commonly 300). The refresh worker respects that cache duration when longer than 90 seconds.
- **Live API connectivity is not claimed verified**: automated tests mock the documented responses, and an authorized deployment must use Test API connection. When no slug is configured, the legacy endpoint attempts to query the exact custom/monthly window. A selected modern slug must match the saved dates or will show an explicit error. The provider may refuse or retire legacy access.

## Administration

- Six sections: Overview, Shuffle, EmpireDrop, Shuffle race, Shuffle players, Settings.
- EmpireDrop schedule and API configuration use independent optimistic conflict tokens; unrelated Shuffle settings changes no longer block those forms.
- Successful saves redirect to display persisted values and confirmation receipts. Errors preserve draft form data.
- `/admin/diagnostics` and `/admin/health-report` provide bounded, key-free support information.
- Backups: `/admin/backup` (Shuffle race only), `/admin/recovery-backup` (full admin and two provider snapshots, Superadmin only).

## Data durability

`data/state.json` is authoritative for local installs; migration is additive and writes atomically. **Back up production state before deploying a replacement package.** Do not blindly overwrite a newer production `data/state.json` with the included example/old state. Do not run two state writers simultaneously.

**DigitalOcean App Platform files are ephemeral.** A successful local save is not proof of persistence across container replacement. For durable settings choose a persistent-volume host (e.g. a DigitalOcean Droplet, same one-command launcher), or implement a durable external state store before treating App Platform redeploys as lossless. Keep recovery exports off the web server.

`private/settings.json` retains the provider credential arrangement previously selected. Do not expose its contents through public HTML or API responses.

## Validation

Run `python wager_backend.py --check` after installing dependencies. Python source and Jinja templates can be checked independently without starting workers. Tests use synthetic wager data—no live affiliate API requests are made in CI. End-to-end verification of the live EmpireDrop API requires an authorized affiliate account and an actual owned race slug; the contract is implemented from the supplied OpenAPI specification.
