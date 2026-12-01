# Validation — 2026.12.01-verified-race-publish

## Executed checks

| Check | Result |
|---|---|
| Python suite | 149 tests and 117 additional subtest cases passed; zero skipped |
| Node frontend checks | 12 passed |
| Real Chromium full workflow | 107 checks passed |
| Targeted Chromium history-currency branch | 6 additional checks passed |
| Actual Waitress launch/restart smoke | 61 checks passed across two process launches |
| Runtime used for Python verification | Python 3.13.5 with the full production dependencies installed |

The four Jinja template tests are included in the Python suite. Desktop and mobile browser checks covered widths of 1440, 375, and 390 pixels without page-level JavaScript errors or horizontal overflow. The archive-currency checks confirm that legacy EUR/unknown records do not receive a false USD heading.

## Behavior covered

- The actual unsaved EmpireDrop link and dates are sent to validation.
- Exact provider/date mismatch is shown without altering the published source or standings.
- Adopting provider dates, validating again, and publishing commits source, dates, and the first verified USD snapshot together.
- The current response's eight players appear within a ten-position board, with no invented positions 11–15.
- Explicit source selections, automatic discovery, draft preservation, disabled controls during requests, stale tokens, expired/replayed reviews, changed credentials, and concurrent storage writes are handled correctly.
- Native USD avoids FX. Malformed amounts, invalid identities, wrong periods, provider errors, cache cadence, and retry budgets are exercised.
- The successful source/calendar/snapshot survives restart. Provider failure preserves confirmed data for the same source and period.
- Independent Shuffle values are unchanged by EmpireDrop publication.
- Tuesday 6 PM Eastern recurrence, daylight-saving boundaries, current-week reset, custom periods, and recurrence restoration are exercised.
- Untouched obsolete EmpireDrop defaults migrate once; intentional custom/admin/deployment choices remain intact.
- Historical snapshots survive source changes, monthly boundaries, an offline cutoff, recovery import, and restart. A 20-row publication/archive/recovery case verifies that storage matches the supported dynamic capacity.
- Real-browser publication uses the actual Flask routes and temporary JSON storage, not an HTML-only mock.
- Public headings, countdowns, provider deep links, summary refreshes, source links, error notices, and responsive admin layouts are exercised.

## Production entrypoint smoke

The actual `python wager_backend.py` entrypoint ran under Waitress twice, using temporary settings/state and synthetic provider responses. Its workers populated both leaderboards. The run exercised real password login, all six admin tabs, readiness and health, authenticated validation/publication, public-state updates, removed-route 404s, SIGTERM shutdown, and restart persistence.

All 61 assertions passed. There were no server errors and zero outbound network attempts. The test kept the project's private configuration and data untouched. See docs/SERVER_RESTART_VERIFICATION_20261201.json for the safe receipt.

## Live EmpireDrop evidence and limits

Authorized read-only checks of the actual current race returned HTTP 200 with native USD, ten positions, a 300-second provider cache, and eight nonzero participants at the observed time. Both urllib and Requests 2.34.2 succeeded in a bounded same-endpoint, same-authentication, same-proxy/TLS comparison. No TLS or network control was bypassed. See docs/EMPIREDROP_VERIFIED_RACE_20261201.json and docs/EMPIREDROP_TRANSPORT_VERIFICATION_20261201.json.

Separate direct application-preview requests from this build environment timed out. The comparison did not establish a deterministic transport defect or explain those intermittent failures. A live provider response captured during this work was therefore replayed through the exact application preview, atomic publication, public projection, and restart path in an isolated temporary instance. That path returned HTTP 200, displayed eight USD rows and ten positions, retained the 90-second public polling interval, preserved Shuffle settings, and restored the same source/dates/rows after restart. See docs/EMPIREDROP_APPLICATION_VERIFICATION_20261201.json.

These are point-in-time API observations and isolated application checks. They are not a claim that this package has already been installed on the hosted website or that the provider will never time out. A queued refresh alone is never presented as a successful provider confirmation.

## Package verification

The delivered Full Project and Update ZIPs pass CRC checks. Every immutable application file matches BUILD_MANIFEST.json. A fresh extraction of the Update ZIP, with no private settings or runtime state, passes the strict release check for all 13 Python modules and 18 Jinja templates, the complete Python suite, and the Node frontend checks.

The Full Project archive retains the exact prior private settings and account seed. Neither project archive contains runtime data/state.json, locks, bytecode, test caches, node_modules, a virtual environment, or retired boss/arcade code. The complete Code Blocks ZIP includes all text files, including Procfile, and explicitly identifies the binary logo assets in the project packages.

## Reproducing the checks

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs
~~~

pytest may be installed separately as a development runner. The optional browser suite uses tests/serve_ui_fixture.py and tests/test_ui_browser.cjs with development-only Playwright/Chromium. Those browser tools are outside the production requirements.

No GitHub push, hosted deployment, external message, or hosted configuration change was performed.
