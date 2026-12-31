# Changed-file update — 2026.12.02-shuffle-manual-history

## Apply this patch to the uniform-interface release

This patch targets `2026.12.01-uniform-interface`. It contains changed files and new regression tests, not a complete application. Keep a current recovery export and a copy of the existing project. Stop the application, merge the patch's `redhunllef/` contents into the existing project using the same paths, then run `python wager_backend.py --check` and restart normally with `python wager_backend.py`. Include the updated manifest and new test files. Preserve the existing data and private configuration directories; the patch carries neither.

On first startup, the stored Shuffle recurrence flag becomes false. Valid saved start/end timestamps, overrides, result snapshots, archives, accounts, and keys are retained. No ended race is automatically advanced. If the earlier version already moved your dates, select the intended start and end in Admin → Shuffle setup, review, and confirm once. The patch does not guess which prior period you want to publish.

After restarting, reload the admin page. Check Top 15 under Shuffle players, publish one intended date change through the review screen, and open History. Saved history is identified as provisional while an exact-period provider check is pending. The existing provider and browser refresh intervals remain in force.

For rollback, retain the previous project plus its pre-update recovery copy together: older builds do not understand custom-period history entries created by this patch. Use those matching code/data copies if rolling back instead of mixing versions.

## Prior full-project deployment guidance

### Uniform-interface release

## Existing installation

Use the Update ZIP. Keep a current private recovery export and a copy of the prior project. Extract redhunllef/ into a clean application folder. Stop the old process before copying its current data/, private/, root settings.json, and integrations.json into the new folder. Retain the same environment configuration and any external STATE_FILE location. Install requirements, run the strict release check, and start with python wager_backend.py from the new folder. Keep the previous folder as the rollback copy; using a clean folder also removes unreferenced boss/game files left by much older releases.

The Update ZIP excludes data/, private/, settings.json, integrations.json, locks, bytecode, and runtime backups. Its immutable manifest excludes these mutable paths, so normal administration does not invalidate release checks.

## One-time EmpireDrop correction

The migration recognizes untouched old automatic/monthly defaults and adopts the verified current source plus its custom dates in one saved upgrade. It records the prior configuration and creates a recovery copy. A migration marker prevents later restarts from repeating it.

Explicit source overrides, nondefault/custom calendars, and evidence of earlier deliberate EmpireDrop edits are retained. For these installations, use the combined editor's current Red race shortcut and validate/publish once. The new editor shows the current source and published dates clearly.

The current race closes Dec 30 at 7 PM Eastern. Its custom period remains fixed after it ends. Select and validate the next provider race deliberately, or return to automatic monthly selection after a matching monthly provider race exists.

## Preserve live data across hosting replacements

Copying the current data directory while the old process is stopped retains data/state.json and its recovery records. An external persistent STATE_FILE path can remain the same. A deployment that creates a fresh filesystem cannot obtain the old instance's local state from this ZIP. Export a current recovery checkpoint and include it at private/recovery.seed.json before that replacement, or use an existing durable state path.

DigitalOcean documents the normal App Platform local filesystem as ephemeral: https://docs.digitalocean.com/products/app-platform/how-to/store-data/ . No external storage infrastructure is created by this update.

## Check the installed release

- /healthz returns 2026.12.01-uniform-interface.
- /readyz confirms readable and writable saved state.
- EmpireDrop shows the intended race, Nov 30 3 PM → Dec 30 7 PM Eastern, unless a deliberate prior custom configuration was preserved.
- Successful provider confirmation populates USD standings up to the actual race capacity. A queued refresh alone is not confirmation.
- All six admin sections remain available. A race publication updates the source, schedule, and initial verified standings together.
- Admin EmpireDrop standings show the saved provider user ID under each name. Preview and saved-history rows show the same ID with a Copy ID action. Legacy rows without an ID remain readable and say ID not available.

## Rollback

Stop the application. Preserve the current state and a recovery export before restoring old code. If the previous release cannot read an upgraded state/backup format, restore its matching pre-update recovery copy alongside that release. Never overwrite current data with the old bundled account seed.

Full recovery includes EmpireDrop history, current standings, both schedules, accounts, signing material, Shuffle history, and inactive archives. Retained historical results are last confirmed snapshots, not independently certified final settlement.

## Prize and admin update

Existing correctly selected November 30–December 30 EmpireDrop installations gain the $2,000 advertised USD pool automatically, without resetting dates or waiting for another provider response. No current standings, credentials, accounts, or Shuffle prizes are replaced.

Ten placement rewards are configured in the combined EmpireDrop editor. Published settings, current confirmed snapshots, archived terms, and private recovery include the exact integer-cent amounts. Malformed optional legacy prize metadata is retained inert while valid standings remain usable.

After updating, confirm the release, current dates, public $2,000 pool, and admin prize editor. Configure individual USD rewards when ready; the total must balance before publishing them. Both provider headings and all refresh/counter intervals remain unchanged.

## User ID display update

This release exposes the provider IDs that were already retained in current and historical snapshots. There is no new storage format, credential setup, or required date/prize reset. Existing saved IDs display immediately; an older current snapshot missing IDs needs a later successful provider response to fill them. Historical IDs remain exactly as recorded. Full private recovery already includes these fields and continues to preserve them.

The complete project and update include the prior $2,000 pool, top-ten reward editor, schedule fixes, and admin layout. The public page keeps its masked names and opaque row IDs.

## Interface overhaul update

This version changes templates, shared styles, and browser controllers. There is no new state migration or provider reconfiguration requirement. Your saved calendars, prize allocations, provider IDs, account configuration and recovery data are retained.

All CSS and JavaScript use the existing content-based asset versioning. Restart the application after replacing the files; a normal page reload then requests the new asset version. The browser UI still checks saved results every 90 seconds.

Check both provider tabs after upgrading: their countdown, prize pool and leaderboard layout should match. In admin, use the section links, test the EmpireDrop player/ID search, and confirm your saved dates and rewards. This local package does not modify the hosted deployment.
