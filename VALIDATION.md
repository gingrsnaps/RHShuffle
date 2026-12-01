# Validation — 2026.12.01-uniform-interface

## Current release results

| Check | Result |
|---|---|
| Python regression suite | 193 tests and 161 subtest cases passed; zero skipped |
| Node frontend and admin tests | 27 passed; zero skipped |
| Template compilation | 19 templates; included in the Python suite |
| Managed Chromium review | Public, history, sign-in and all six admin sections reviewed; 22 recorded workflow/layout checks |
| Responsive browser widths | 320px, 375px, 768px and desktop; details in the browser receipt |
| Local request benchmark | 700 measured requests after warmup, seven routes, all HTTP 200; no provider HTTP calls |
| Conditional public response | Matching ETag returns a bodyless HTTP 304 |
| Production dependency changes | None |

The browser receipt is `docs/BROWSER_UNIFORM_VERIFICATION.json`. It distinguishes observations from unit test assertions. Responsive review used real browser viewports inside same-origin preview frames and is not a physical-device or Safari test.

## New behavior checks

The Node suite includes shared-clock coverage for upcoming, active, ended and missing schedules; invalid timestamps; exact second/minute/day boundaries; explicit zero digits; 123-day periods; a 167-hour daylight-saving week; incorrect browser clocks corrected by server time; tab switching without new timer loops; and cached rendering without unchanged DOM writes. A slow-response case verifies that tab/visibility repaints retain the same latency-adjusted time as the shared tick.

Three focused admin search tests cover matching full names and provider IDs, truthful empty/unmatched counts, clearing the query, and reapplying a query to updated rows without modifying records.

The full Python suite continues to cover source selection, schedule boundaries, weighted Shuffle parsing, last confirmed data retention, USD/FX handling, private/public ID separation, prize sums, review ticket scope/expiry, atomic publication, recurrence restoration, restart, history and recovery. The new public macro increases the included template subtests from 18 to 19.

## Browser workflows

Both provider cards and podiums were compared directly. Mobile corrections were verified for readable dates, equal-height sponsor cards, natural table wrapping and no page-wide horizontal overflow in the measured views. The mobile Empire standings table retains a readable Place label and full ID text. The header's Leaderboard link keeps EmpireDrop selected, and section anchors account for wrapped sticky navigation.

Admin review exercised player-ID search and clear, exact clipboard copying, native section links, incomplete reward rejection, complete ten-place validation, synthetic publication, date/source changes invalidating the previous review, and resetting to published values. Shuffle's next/current Tuesday shortcuts were checked. The visible save label and Copy name controls were checked after correction.

These operations used the real application routes with synthetic provider responses and temporary JSON storage. They did not change live accounts, dates, rewards or standings. Worker-not-running and Kick warnings in the fixture do not describe the hosted site's state.

## Performance evidence and limits

`docs/HTTP_UNIFORM_BENCHMARK.json` records 100 measured requests per route after five warmups. It uses Flask's test client with synthetic standings and blocks outbound HTTP during measurement. It measures local Python/request/render cost, not web transport, simultaneous-user capacity, production hosting latency or upstream availability. Reproduce with `python tests/benchmark_http.py`.

The interface now uses one shared local clock tick, avoids unchanged digit/class/ARIA writes, and only reformats date windows when their timestamps change. Provider-tab changes create no extra polling intervals. The existing 90-second public feed, 90-second Shuffle baseline, 300-second current Empire cache, 45-second rank arrows and 15-second Empire admin reads remain unchanged.

The production Shuffle delay shown in the screenshot was not independently diagnosed. The screenshot does not contain the underlying provider response. This release exposes the existing diagnostic details more clearly and retains confirmed data, but does not claim a newly verified production connection.

## Preserved source and baseline evidence

The current provider adapters, race processing, storage, runtime worker coordination, public/admin backend projections, weekly history and HTTP routes are byte-for-byte unchanged from the prior user-ID release. Existing private settings/account seed, requirements, runtime version setting, Procfile and hosting specification are unchanged. `config.py` changes only the release label.

The earlier user-ID release's 40-assertion Chromium workflow and 91-check two-launch Waitress restart workflow remain in `docs/BROWSER_USER_IDS_VERIFICATION.json` and `docs/WAITRESS_USER_IDS_RESTART_VERIFICATION.json`. They are historical baseline records, not counted as newly executed checks here. The older prize receipts are likewise retained as dated evidence.

## Package verification

Both project ZIPs receive CRC and immutable-file SHA-256 checks. A clean Update extraction passes `python wager_backend.py --check` for 13 Python modules and 19 templates. The final source passes the complete Python and Node suites. The Full Project ZIP includes the unchanged existing private seed/configuration; the Update ZIP excludes private configuration and all runtime state.

Neither archive includes live `data/state.json`, caches, lock files, a virtual environment, developer browser packages, the local preview harness, or retired boss/game services. The Code Blocks archive includes every UTF-8 source/documentation file plus an index and combined source document; binary logo assets remain in both runnable project archives.

## Reproduce

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs tests/test_admin_uniform.cjs
python tests/benchmark_http.py
~~~

pytest is an optional development runner. The included historical Playwright fixture scripts remain available as development tools; they are not runtime dependencies. No GitHub push or hosted deployment is performed by this package.
