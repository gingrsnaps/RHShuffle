# Validation for 2026.12.31-empiredrop-history-ids

All checks used isolated test stores and synthetic responses. No production account, provider credential or live leaderboard was used to fetch results.

| Check | Result |
|---|---|
| Python regression suite with outbound sockets blocked | 228 tests passed, including 14 new EmpireDrop history cases |
| Node controller tests | 49 passed |
| Chromium public and authenticated history flows | 33 checks passed, including desktop and 375px mobile views |
| Chromium private player ID flows | 40 checks passed |
| Chromium archive currency compatibility | 6 checks passed |
| Packaged release | ZIP integrity, file hashes and strict release check on clean extraction |

The cutoff tests use November 30 at 3 PM EST through December 30, 2026 at 7 PM EST. Coverage includes the last second before closing, exact cutoff, an unchanged published selection, a pre-close cache, the next worker write, restart, full recovery, same-date races with different IDs, and missing or rejected API results. Access tests cover session expiry, CSRF, Superadmin retrieval, duplicate names and leading zeroes.

## Repeat the checks

Install `requirements.txt` and run from the project root.

~~~bash
python wager_backend.py --check
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/test_frontend.cjs tests/test_admin_uniform.cjs tests/test_admin_top15_frontend.cjs tests/test_admin_schedule_frontend.cjs tests/test_history_frontend.cjs
~~~

For the focused browser check, start `python tests/serve_ui_fixture.py --history` in one terminal and run `node tests/test_empire_history_browser.cjs` in a second terminal with Playwright and Chromium installed. Use `UI_CHROME_PATH` for a local Chromium executable. The fixture binds only to loopback and uses a temporary store and simulated provider results. Playwright and Node are development tools.

The private ID harness uses the separate ordinary fixture and `tests/test_admin_user_ids.cjs`. The legacy archive-currency branch runs with `UI_HISTORY_ONLY=1` in `tests/test_ui_browser.cjs`. Browser checks cover these scopes. Older reports in `docs/` describe their original builds.

## Live verification

Whether the partner account still exposes the Dec 30 ranking and every player ID can only be established against the deployed account or its saved results. A passed release check validates the program and packaging. It cannot establish the contents of the live archive.
