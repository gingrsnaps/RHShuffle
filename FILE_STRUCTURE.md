# Full project file map

Release **2026.12.31-empiredrop-history-ids** ships as one `redhunllef/` directory. The two files in `private/` are existing setup material and are excluded from immutable release checks.

| File | Purpose |
|---|---|
| `BUILD_MANIFEST.json` | Immutable file SHA-256 manifest |
| `CHANGES.md` | Release documentation |
| `FILE_STRUCTURE.md` | Release documentation |
| `Procfile` | Host launch command |
| `README.md` | Release documentation |
| `START_HERE.md` | Release documentation |
| `SUGGESTIONS.md` | Release documentation |
| `UPDATE.md` | Release documentation |
| `VALIDATION.md` | Release documentation |
| `app.yaml` | Existing hosting specification |
| `config.py` | Runtime configuration |
| `docs/ADMIN_USER_IDS.md` | EmpireDrop race and player identity guide |
| `docs/BROWSER_PRIZE_VERIFICATION.json` | Contract, schedule, or verification evidence |
| `docs/BROWSER_UNIFORM_VERIFICATION.json` | Contract, schedule, or verification evidence |
| `docs/BROWSER_USER_IDS_VERIFICATION.json` | Contract, schedule, or verification evidence |
| `docs/EMPIREDROP_API_CONTRACT.md` | Contract, schedule, or verification evidence |
| `docs/EMPIREDROP_APPLICATION_VERIFICATION_20261201.json` | Contract, schedule, or verification evidence |
| `docs/EMPIREDROP_SCHEDULE_FIX.md` | Contract, schedule, or verification evidence |
| `docs/EMPIREDROP_TRANSPORT_VERIFICATION_20261201.json` | Contract, schedule, or verification evidence |
| `docs/EMPIREDROP_VERIFIED_RACE_20261201.json` | Contract, schedule, or verification evidence |
| `docs/HTTP_UNIFORM_BENCHMARK.json` | Contract, schedule, or verification evidence |
| `docs/INTERFACE_OVERHAUL.md` | Contract, schedule, or verification evidence |
| `docs/PRIZES_AND_ADMIN.md` | Contract, schedule, or verification evidence |
| `docs/SERVER_RESTART_VERIFICATION_20261201.json` | Contract, schedule, or verification evidence |
| `docs/SHUFFLE_ADMIN_REPAIR_VERIFICATION.json` | Previous Shuffle release test receipt |
| `docs/WAITRESS_PRIZE_RESTART_VERIFICATION.json` | Contract, schedule, or verification evidence |
| `docs/WAITRESS_USER_IDS_RESTART_VERIFICATION.json` | Contract, schedule, or verification evidence |
| `docs/empiredrop-openapi.yaml` | Contract, schedule, or verification evidence |
| `empiredrop.py` | Provider adapter, race validation, USD conversion and masked history |
| `integrations.py` | Shuffle and Kick adapters |
| `presentation.py` | Public and admin projections |
| `private/admin_store.seed.json` | Unchanged existing account/configuration seed |
| `private/settings.json` | Unchanged existing account/configuration seed |
| `race.py` | Shuffle race processing |
| `race_support.py` | Shared values and Eastern-time helpers |
| `release_check.py` | Strict release verification |
| `requirements.txt` | Production dependencies |
| `runtime.py` | Independent worker coordination |
| `runtime.txt` | Existing host Python version setting |
| `static/admin-empiredrop.js` | EmpireDrop editor, private search, player IDs and race retrieval |
| `static/admin-feedback.js` | Browser asset |
| `static/admin-health.js` | Browser asset |
| `static/admin-modern.css` | Browser asset |
| `static/app.js` | Browser asset |
| `static/design-system.css` | Browser asset |
| `static/dual-modern.css` | Browser asset |
| `static/empiredrop.css` | Browser asset |
| `static/empiredrop.js` | Browser asset |
| `static/experience.js` | Browser asset |
| `static/history-empiredrop.js` | 90-second saved history refresh |
| `static/history.css` | Browser asset |
| `static/history.js` | Browser asset |
| `static/race-clock.js` | Browser asset |
| `static/rank-motion.js` | Browser asset |
| `static/redlogo.ico` | Browser asset |
| `static/redlogo.png` | Browser asset |
| `static/style.css` | Browser asset |
| `storage.py` | Atomic storage, recovery and archive retention |
| `store_schema.py` | Migration and store validation |
| `telemetry.py` | Independent health and timing |
| `templates/admin.html` | Server-rendered interface |
| `templates/admin_attention.html` | Server-rendered interface |
| `templates/admin_empire_history.html` | Protected archive, search and retrieval controls |
| `templates/admin_empiredrop.html` | Server-rendered interface |
| `templates/admin_health.html` | Server-rendered interface |
| `templates/admin_overview.html` | Server-rendered interface |
| `templates/admin_players.html` | Server-rendered interface |
| `templates/admin_race.html` | Server-rendered interface |
| `templates/admin_settings.html` | Server-rendered interface |
| `templates/admin_shuffle.html` | Server-rendered interface |
| `templates/base.html` | Server-rendered interface |
| `templates/change_review.html` | Server-rendered interface |
| `templates/error.html` | Server-rendered interface |
| `templates/history.html` | Server-rendered interface |
| `templates/history_empire_results.html` | Masked historical results and server-rendered refresh panel |
| `templates/history_empiredrop.html` | Public EmpireDrop history page |
| `templates/history_tabs.html` | History provider navigation |
| `templates/icons.html` | Server-rendered interface |
| `templates/index.html` | Server-rendered interface |
| `templates/login.html` | Server-rendered interface |
| `templates/macros.html` | Server-rendered interface |
| `templates/public_components.html` | Server-rendered interface |
| `templates/recovery_panel.html` | Server-rendered interface |
| `tests/benchmark_http.py` | Regression test or synthetic fixture |
| `tests/fixtures/legacy_seed.json` | Regression test or synthetic fixture |
| `tests/serve_ui_fixture.py` | Regression test or synthetic fixture |
| `tests/test_admin_schedule_frontend.cjs` | Draft and schedule shortcut regression tests |
| `tests/test_admin_top15_frontend.cjs` | Top 15 live table regression tests |
| `tests/test_admin_uniform.cjs` | Regression test or synthetic fixture |
| `tests/test_admin_user_ids.cjs` | Regression test or synthetic fixture |
| `tests/test_calendar_cycles.py` | Regression test or synthetic fixture |
| `tests/test_empire_history.py` | EmpireDrop cutoff, identity, public and retrieval regression tests |
| `tests/test_empire_history_browser.cjs` | Desktop and mobile EmpireDrop history browser checks |
| `tests/test_empire_persistence.py` | Regression test or synthetic fixture |
| `tests/test_empire_prizes.py` | Regression test or synthetic fixture |
| `tests/test_empire_prizes_persistence.py` | Regression test or synthetic fixture |
| `tests/test_empire_publish.py` | Regression test or synthetic fixture |
| `tests/test_empire_user_ids.py` | Regression test or synthetic fixture |
| `tests/test_empire_user_ids_persistence.py` | Regression test or synthetic fixture |
| `tests/test_empiredrop_contract.py` | Regression test or synthetic fixture |
| `tests/test_empiredrop_regressions.py` | Regression test or synthetic fixture |
| `tests/test_frontend.cjs` | Regression test or synthetic fixture |
| `tests/test_history_frontend.cjs` | Completed-period navigation and refresh regression tests |
| `tests/test_history_manual_schedule.py` | Saved/custom period and worker regression tests |
| `tests/test_http.py` | Regression test or synthetic fixture |
| `tests/test_manual_shuffle_schedule.py` | Manual date and legacy migration regression tests |
| `tests/test_provider_cadence.py` | Regression test or synthetic fixture |
| `tests/test_shuffle_admin_top15.py` | Top 15 HTTP regression tests |
| `tests/test_shuffle_stability.py` | Regression test or synthetic fixture |
| `tests/test_templates.py` | Regression test or synthetic fixture |
| `tests/test_ui_browser.cjs` | Regression test or synthetic fixture |
| `wager_backend.py` | Web app, protected admin routes, and Python entrypoint |
| `weekly_history.py` | Exact saved-period and calendar history |

## Created at runtime

The running installation owns `data/state.json`, local recovery snapshots and locks. Preserve the existing data directory or configured state path on upgrade. Full recovery exports include protected player IDs and should be kept private.
