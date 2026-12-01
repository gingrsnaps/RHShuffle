# Improvements and operational follow-through

## Implemented in this release

| Improvement | Result |
|---|---|
| Verify source and dates together | One draft, provider comparison, and atomic publication |
| Use the actual current race | Verified Red race shortcut and conservative default migration |
| Preserve drafts on failure | Rejected requests and conflicts leave the editor intact |
| Expose useful provider diagnostics | Last confirmation, next check, error category, source, dates, cache, and currency |
| Respect actual race capacity | Ten places for the current provider race, with dynamic supported capacity |
| Keep historical confirmed results | Up to 24 period/source snapshots in admin and full recovery |
| Make date resets reliable | Fresh server-calculated Tuesday dates and verified EmpireDrop reset drafts |
| Improve responsive administration | Clear published/draft sections, secondary advanced controls, readable tables |
| Verify changes before delivery | HTTP, persistence, calendar, real-browser, and packaged-release checks |

## Hosting and maintenance decisions

The remaining items concern the deployment and maintenance process. They are not additional default modes in the application.

1. **Use a durable state location on the actual host.** The included application uses JSON and supports an explicit STATE_FILE path. A hosting instance replacement must retain that path or receive a current recovery seed. DigitalOcean's standard App Platform local filesystem is ephemeral: https://docs.digitalocean.com/products/app-platform/how-to/store-data/ . This package does not provision an external storage service.
2. **Keep a recent recovery export outside the running instance.** Take one before releases and material schedule changes. Periodically restore a copy to an isolated instance and verify accounts, dates, standings, and history. Recovery exports already include those records.
3. **Run the included regression checks before future releases.** The Python and Node checks are suitable for a CI job; the optional browser fixture requires development-only Playwright/Chromium. A repository CI workflow and deployment connection must target the actual repository/host rather than an assumed environment.
4. **Review the next provider race before this one ends.** The selected current race closes December 30, 2026, at 7 PM Eastern and retains its final confirmed view afterward. Paste the next official race link, inspect its dates, and publish it when appropriate. The discovery list contains running races, so a scheduled future race may need a direct link.
5. **Monitor provider confirmation separately from uptime.** The admin already distinguishes a functioning website from stale provider data. An external alerting destination can consume that status when the operator chooses where alerts should go.

Do not change the requested refresh cadence, Shuffle recurrence, or current provider window as a side effect of future visual or hosting work. Keep the deprecated EmpireDrop endpoint and removed boss feature inactive.
