# Validation — 2026.12.02-shuffle-manual-history

## Executed regression checks

| Check | Result |
|---|---|
| Complete Python regression suite | 214 tests plus 182 subtest cases passed; no failures, errors, or skips |
| Executing frontend/controller and static regression checks | 49 Node tests passed; no failures or skips |
| New top-15 checks | Real records, 15 visual slots, searches, exports, overrides, refresh, focus, and admin-only names |
| New schedule checks | Exact saved dates through native review/confirmation, status/public reads, restart, and legacy restore |
| New history checks | Exact-window snapshots, custom periods, failed provider checks, matched prizes/overrides, cross-process guard, and one-to-four-period navigation |
| Dependencies and refresh cadence | Existing pinned production dependencies and polling intervals retained |

`docs/SHUFFLE_ADMIN_REPAIR_VERIFICATION.json` contains the machine-readable test receipt. The full Python suite ran with outbound requests blocked. Provider responses in regression cases are synthetic, controlled fixtures. The six new Python top-15 tests, six manual-calendar tests, nine history tests, and 22 new JavaScript tests are included in the patch.

## Reproduced and corrected behavior

An expired Tuesday-to-Tuesday save previously enabled recurrence, and the next runtime read could advance the submitted period. The regression now saves Nov 24–Dec 1 after its cutoff through the complete review/confirmation path, follows the redirect, reads both APIs, restarts the runtime, and verifies that the exact timestamps remain saved. Custom hours and minutes receive the same checks. A legacy true weekly flag becomes false while retaining dates, state, and account material.

The history fixtures reproduce missing saved snapshots, omitted custom periods, custom cache validation failures, and duplicate concurrent checks. Saved snapshot fallback is clearly provisional, and a successful exact-period request replaces it with provider-confirmed results. Failed requests retain saved rows. Duplicate archived windows with identical provider timestamps use the same latest context for rows, overrides, and prizes.

The new JavaScript tests execute the shipped controllers in a DOM harness. They verify open-position rendering, draft-state labels, the explicit discard action, slow preset-response handling, custom history navigation, invalid-response retention, and unchanged 90-second polling. Earlier browser screenshots and benchmark receipts under docs/ document the previous uniform-interface release; they are not new browser or performance measurements for this patch.

## Packaging verification

The patch is checked by overlaying its files onto a fresh extraction of `2026.12.01-uniform-interface`, running `python wager_backend.py --check`, and comparing immutable SHA-256 hashes. The archive excludes live data, private settings, credentials, locks, and bytecode. New regression test files and the updated manifest are part of the overlay.

## Reproduce

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/test_frontend.cjs tests/test_admin_uniform.cjs tests/test_admin_top15_frontend.cjs tests/test_admin_schedule_frontend.cjs tests/test_history_frontend.cjs
python wager_backend.py --check
```

A public-site request during diagnosis timed out. These results establish the code behavior under controlled responses; they do not certify live Shuffle or EmpireDrop availability or recover records already absent from the saved state and upstream service.
