# Validation — 2026.12.01-admin-user-ids

## Executed results

| Check | Result |
|---|---|
| Python suite | 193 tests and 160 additional subtest cases passed; zero skipped |
| Node frontend tests | 17 passed |
| Focused Chromium user-ID workflow | 40 assertions passed; zero browser runtime errors |
| Actual Waitress launch/restart smoke | 91 checks passed across two process launches |
| Runtime | Python 3.13.5 and Waitress 3.0.2, with all production dependencies installed |

The four template tests and their 18 template subtests are included in the Python count. Browser checks use the actual isolated Flask fixture, with desktop and mobile viewports. Screenshots are inspected internally; synthetic QA images are not bundled as production content.

## User ID checks

- Protected current status, validation preview, publication responses, and history expose the exact saved provider `user.hash_id` as `provider_id`.
- Two identically masked names retain distinct IDs. Leading zeros and mixed case survive storage, restart, history, and full recovery.
- A display-name change keeps the same provider identity and public opaque identifier.
- Missing legacy IDs remain valid, without fabricated identifiers. Stale ID-less recovery material cannot overwrite a newer confirmed snapshot.
- Failed provider checks retain last confirmed IDs and wagers. Malformed non-string recovered IDs cannot overwrite saved results.
- Public HTML and JSON retain masked names and separate opaque identifiers, without raw provider IDs or private history. Logged-out requests cannot read protected identity endpoints.
- Browser checks cover full IDs, accessible copy controls, clipboard success/failure feedback, 160-character mobile wrapping, markup treated as text, session-expiry cleanup, and preservation of keyboard focus/manual ID selection during unchanged polls.
- The previous source, dates, prize pool, top-ten reward editor, and refresh cadence remain covered by the complete regression suite.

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

The focused browser workflow uses the actual Flask application and temporary JSON storage. It checks ID rendering in server HTML and client updates, expands the validation player preview, publishes a reviewed fixture race, checks archived IDs, copies IDs, and verifies mobile readability. All accounts and provider responses are synthetic. The safe current-release receipt is docs/BROWSER_USER_IDS_VERIFICATION.json.

The real `python wager_backend.py` entrypoint ran under Waitress twice. Its real worker loops used synthetic responses while outbound HTTP/socket access was blocked. Authenticated current status, preview, publish, history, full recovery export, graceful shutdown, and restart preserved the exact provider IDs. Public responses omitted raw IDs throughout. All 91 assertions passed with zero server errors. Project private/data fingerprints remained unchanged. See docs/WAITRESS_USER_IDS_RESTART_VERIFICATION.json.

The prior prize/admin release's 158-assertion browser workflow, six archive-currency checks, and 78-check Waitress receipt remain in docs/BROWSER_PRIZE_VERIFICATION.json and docs/WAITRESS_PRIZE_RESTART_VERIFICATION.json as explicitly dated baseline evidence. They are not counted again as fresh user-ID browser checks.

## Provider and package limits

This user-ID update does not make new production API calls, choose a real per-place payout split, push to GitHub, or deploy the hosted site. It uses the previously verified current race, the supplied official OpenAPI contract, and the user's confirmed $2,000 announcement. The earlier dated API/transport records remain in docs/ as evidence of that earlier observation; they are not a new release's live connectivity claim.

The production prize default is the current $2,000 pool only. Individual USD rewards remain unannounced until the administrator configures and publishes them. This avoids inventing an exact USD split from provider amounts denominated in its default currency.

Fresh project ZIPs pass CRC and immutable-file SHA-256 checks. A clean extraction of the Update ZIP passes the strict release check for all 13 Python modules and 18 templates, the complete Python suite, and the Node frontend tests. The Full Project ZIP retains the exact prior private settings/account seed. Runtime state, caches, locks, virtual environments, developer browser packages, and retired boss/game code are excluded.

## Reproduce

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs
~~~

pytest can be installed separately as a development runner. Browser validation uses tests/serve_ui_fixture.py with tests/test_admin_user_ids.cjs for this focused change, and tests/test_ui_browser.cjs for the full prize workflow, using development-only Playwright/Chromium. No new production dependencies were added.
