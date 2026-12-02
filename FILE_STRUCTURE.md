# Complete project file map

Release **2026.12.02-shuffle-manual-history**.

Both project archives use the `redhunllef/` root. The Full Project archive adds only the two existing private seed/configuration files. The Update archive excludes all mutable data and private configuration.

| File | Purpose | Package |
|---|---|---|
| `BUILD_MANIFEST.json` | Immutable file SHA-256 manifest | Full + Update |
| `CHANGES.md` | Release documentation | Full + Update |
| `FILE_STRUCTURE.md` | Release documentation | Full + Update |
| `Procfile` | Host launch command | Full + Update |
| `README.md` | Release documentation | Full + Update |
| `START_HERE.md` | Release documentation | Full + Update |
| `SUGGESTIONS.md` | Release documentation | Full + Update |
| `UPDATE.md` | Release documentation | Full + Update |
| `VALIDATION.md` | Release documentation | Full + Update |
| `app.yaml` | Existing hosting specification | Full + Update |
| `config.py` | Runtime configuration | Full + Update |
| `docs/ADMIN_USER_IDS.md` | Contract, schedule, or verification evidence | Full + Update |
| `docs/BROWSER_PRIZE_VERIFICATION.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/BROWSER_UNIFORM_VERIFICATION.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/BROWSER_USER_IDS_VERIFICATION.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/EMPIREDROP_API_CONTRACT.md` | Contract, schedule, or verification evidence | Full + Update |
| `docs/EMPIREDROP_APPLICATION_VERIFICATION_20261201.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/EMPIREDROP_SCHEDULE_FIX.md` | Contract, schedule, or verification evidence | Full + Update |
| `docs/EMPIREDROP_TRANSPORT_VERIFICATION_20261201.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/EMPIREDROP_VERIFIED_RACE_20261201.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/HTTP_UNIFORM_BENCHMARK.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/INTERFACE_OVERHAUL.md` | Contract, schedule, or verification evidence | Full + Update |
| `docs/PRIZES_AND_ADMIN.md` | Contract, schedule, or verification evidence | Full + Update |
| `docs/SERVER_RESTART_VERIFICATION_20261201.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/WAITRESS_PRIZE_RESTART_VERIFICATION.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/WAITRESS_USER_IDS_RESTART_VERIFICATION.json` | Contract, schedule, or verification evidence | Full + Update |
| `docs/empiredrop-openapi.yaml` | Contract, schedule, or verification evidence | Full + Update |
| `empiredrop.py` | Independent EmpireDrop adapter and schedule | Full + Update |
| `integrations.py` | Shuffle and Kick adapters | Full + Update |
| `presentation.py` | Public and admin projections | Full + Update |
| `private/admin_store.seed.json` | Unchanged existing account/configuration seed | Full only |
| `private/settings.json` | Unchanged existing account/configuration seed | Full only |
| `race.py` | Shuffle race processing | Full + Update |
| `race_support.py` | Shared values and Eastern-time helpers | Full + Update |
| `release_check.py` | Strict release verification | Full + Update |
| `requirements.txt` | Production dependencies | Full + Update |
| `runtime.py` | Independent worker coordination | Full + Update |
| `runtime.txt` | Existing host Python version setting | Full + Update |
| `static/admin-empiredrop.js` | Browser asset | Full + Update |
| `static/admin-feedback.js` | Browser asset | Full + Update |
| `static/admin-health.js` | Browser asset | Full + Update |
| `static/admin-modern.css` | Browser asset | Full + Update |
| `static/app.js` | Browser asset | Full + Update |
| `static/design-system.css` | Browser asset | Full + Update |
| `static/dual-modern.css` | Browser asset | Full + Update |
| `static/empiredrop.css` | Browser asset | Full + Update |
| `static/empiredrop.js` | Browser asset | Full + Update |
| `static/experience.js` | Browser asset | Full + Update |
| `static/history.css` | Browser asset | Full + Update |
| `static/history.js` | Browser asset | Full + Update |
| `static/race-clock.js` | Browser asset | Full + Update |
| `static/rank-motion.js` | Browser asset | Full + Update |
| `static/redlogo.ico` | Browser asset | Full + Update |
| `static/redlogo.png` | Browser asset | Full + Update |
| `static/style.css` | Browser asset | Full + Update |
| `storage.py` | Atomic JSON persistence and recovery | Full + Update |
| `store_schema.py` | Migration and store validation | Full + Update |
| `telemetry.py` | Independent health and timing | Full + Update |
| `templates/admin.html` | Server-rendered interface | Full + Update |
| `templates/admin_attention.html` | Server-rendered interface | Full + Update |
| `templates/admin_empiredrop.html` | Server-rendered interface | Full + Update |
| `templates/admin_health.html` | Server-rendered interface | Full + Update |
| `templates/admin_overview.html` | Server-rendered interface | Full + Update |
| `templates/admin_players.html` | Server-rendered interface | Full + Update |
| `templates/admin_race.html` | Server-rendered interface | Full + Update |
| `templates/admin_settings.html` | Server-rendered interface | Full + Update |
| `templates/admin_shuffle.html` | Server-rendered interface | Full + Update |
| `templates/base.html` | Server-rendered interface | Full + Update |
| `templates/change_review.html` | Server-rendered interface | Full + Update |
| `templates/error.html` | Server-rendered interface | Full + Update |
| `templates/history.html` | Server-rendered interface | Full + Update |
| `templates/icons.html` | Server-rendered interface | Full + Update |
| `templates/index.html` | Server-rendered interface | Full + Update |
| `templates/login.html` | Server-rendered interface | Full + Update |
| `templates/macros.html` | Server-rendered interface | Full + Update |
| `templates/public_components.html` | Server-rendered interface | Full + Update |
| `templates/recovery_panel.html` | Server-rendered interface | Full + Update |
| `tests/benchmark_http.py` | Regression test or synthetic fixture | Full + Update |
| `tests/fixtures/legacy_seed.json` | Regression test or synthetic fixture | Full + Update |
| `tests/serve_ui_fixture.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_admin_uniform.cjs` | Regression test or synthetic fixture | Full + Update |
| `tests/test_admin_user_ids.cjs` | Regression test or synthetic fixture | Full + Update |
| `tests/test_calendar_cycles.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empire_persistence.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empire_prizes.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empire_prizes_persistence.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empire_publish.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empire_user_ids.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empire_user_ids_persistence.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empiredrop_contract.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_empiredrop_regressions.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_frontend.cjs` | Regression test or synthetic fixture | Full + Update |
| `tests/test_http.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_provider_cadence.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_shuffle_stability.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_templates.py` | Regression test or synthetic fixture | Full + Update |
| `tests/test_ui_browser.cjs` | Regression test or synthetic fixture | Full + Update |
| `tests/test_admin_top15_frontend.cjs` | Top 15 live table regression tests | Patch |
| `tests/test_shuffle_admin_top15.py` | Top 15 HTTP regression tests | Patch |
| `tests/test_admin_schedule_frontend.cjs` | Draft and schedule shortcut regression tests | Patch |
| `tests/test_manual_shuffle_schedule.py` | Manual date and legacy migration regression tests | Patch |
| `tests/test_history_frontend.cjs` | Completed-period navigation and refresh regression tests | Patch |
| `tests/test_history_manual_schedule.py` | Saved/custom period and worker regression tests | Patch |
| `docs/SHUFFLE_ADMIN_REPAIR_VERIFICATION.json` | Current patch test receipt | Patch |
| `wager_backend.py` | Web app, protected admin routes, and Python entrypoint | Full + Update |
| `weekly_history.py` | Exact saved-period and calendar history | Full + Update |

## Created at runtime

`data/state.json`, recovery snapshots, and lock files belong to the running installation. They are not distributed in either archive. Keep those files and the current private configuration when updating.

## Code Blocks package

The companion archive contains one `.code.md` per UTF-8 text file, `ALL_CODE_BLOCKS.md`, and an index. The binary logo files are preserved in the project archives and listed with hashes in `BINARY_ASSETS.md`.
