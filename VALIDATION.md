# Validation — 2026.12.01-prizes-admin-polish

## Executed results

| Check | Result |
|---|---|
| Python suite | 180 tests and 151 additional subtest cases passed; zero skipped |
| Node frontend tests | 17 passed |
| Full Chromium workflow | 158 assertions passed |
| Targeted archive-currency browser checks | 6 additional assertions passed |
| Actual Waitress launch/restart smoke | 78 checks passed across two process launches |
| Runtime | Python 3.13.5 and Waitress 3.0.2, with all production dependencies installed |

The four template tests and their 18 template subtests are included in the Python count. Desktop browser checks used 1440×1050 and 1920×1080; mobile checks used 375×812 and 390×812. There were no browser runtime errors or page-width overflows. Screenshots were inspected internally; synthetic QA images are not bundled as production content.

## Prize and scope checks

- The known current race shows its user-confirmed $2,000 USD pool before its first provider request.
- Raw provider prize accounting is not mistaken for USD merely because wagers use USD.
- The editor supports ten explicit USD rewards, live allocation totals, and an explicit action to make the reward total the pool.
- All ten blank means no announced placement allocation. Explicit zero means a $0.00 reward. A partially completed or unbalanced allocation fails without changing saved data.
- Negative, malformed, excessive-precision, out-of-range, and invalid-rank input is rejected. Invalid money is rejected before an unnecessary upstream request.
- The preview does not publish new prize values. Publication saves the exact reviewed source, dates, pool, rewards, and initial verified standings together.
- Expired, reused, stale, different-session, changed-credential, and conflicting reviews cannot overwrite published values. Extra unreviewed prize fields in a publication request are ignored.
- Pool-only and reward-only changes update settings tokens and recovery fingerprints.
- Another race, changed dates, or monthly rollover cannot inherit the old announcement.
- A failed provider refresh preserves the correct published prize terms and confirmed rows. A first failure does not fabricate a success timestamp or confirmed metadata.
- Current and archived terms survive restart and full recovery. Historical records keep their own terms, and malformed optional legacy metadata remains inert.
- Source links, dates, rows, and pool resolve from one coherent admin snapshot, including a concurrent-change regression.
- Public reward mapping follows provider source_rank, including ties. The page distinguishes place awards from individual settlement amounts.

## Browser and server evidence

The actual browser suite exercised the Flask application and temporary JSON storage. It entered and published a synthetic ten-place reward schedule, observed the update on an already-open public tab, rebuilt a runtime from the saved store, and confirmed the same reward values. It also checked scope-change clearing, current-race reset, explicit zero, pool-only mode, invalid allocation handling, draft retention, input freezing, published summaries, links, history, countdowns, titles, and responsive layouts.

The real `python wager_backend.py` entrypoint ran under Waitress twice. Its real worker loops used synthetic responses while outbound HTTP/socket access was blocked. Authenticated preview/publish, all admin routes, public output, readiness, recovery export, graceful shutdown, and restart passed all 78 assertions. Project private/data fingerprints remained unchanged. The test's reward allocation was temporary QA data and is not a bundled default.

Safe receipts are included as docs/BROWSER_PRIZE_VERIFICATION.json and docs/WAITRESS_PRIZE_RESTART_VERIFICATION.json.

## Provider and package limits

This correction does not make new production API calls, choose a real per-place payout split, push to GitHub, or deploy the hosted site. It uses the previously verified current race, the supplied official OpenAPI contract, and the user's confirmed $2,000 announcement. The earlier dated API/transport records remain in docs/ as evidence of that earlier observation; they are not a new release's live connectivity claim.

The production prize default is the current $2,000 pool only. Individual USD rewards remain unannounced until the administrator configures and publishes them. This avoids inventing an exact USD split from provider amounts denominated in its default currency.

Fresh project ZIPs pass CRC and immutable-file SHA-256 checks. A clean extraction of the Update ZIP passes the strict release check for all 13 Python modules and 18 templates, the complete Python suite, and the Node frontend tests. The Full Project ZIP retains the exact prior private settings/account seed. Runtime state, caches, locks, virtual environments, developer browser packages, and retired boss/game code are excluded.

## Reproduce

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs
~~~

pytest can be installed separately as a development runner. Browser validation uses tests/serve_ui_fixture.py and tests/test_ui_browser.cjs with development-only Playwright/Chromium. No new production dependencies were added.
