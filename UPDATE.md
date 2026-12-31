# Full-project update guide

**Version 2026.12.31-empiredrop-history-ids** includes the previous Shuffle manual schedule and Top 15 changes. Install this ZIP on its own. There are no new production dependencies, database migrations to run manually, or race settings to resave.

## Preserve your installation

1. In Admin → Settings download the **full private recovery export** (`recovery.seed.json`). It contains the provider snapshots, history, settings and user IDs, along with sensitive account material. The separate Shuffle race backup covers Shuffle only.
2. Keep a rollback copy of the current application, configuration and saved data. Extract the new `redhunllef/` into a clean directory. Keep this ZIP private because it includes the previous setup files.
3. Stop the old process before transferring the final saved state. Retain the deployment environment, especially `APP_STATE_KEY`, `STATE_FILE` and any custom settings or credential paths. Carry forward your current `private/` directory, any root `settings.json` and `integrations.json`, and the current `data/` directory. Your current files take precedence over the bundled seed and settings.
4. On a replacement host without durable storage, place your recent full export at `private/recovery.seed.json` in the new installation **before its first startup**. Retain your current provider settings and environment. An existing `state.json` or legacy local database takes precedence over the seed. Keep old state intact in a rollback copy.
5. From the new application directory, install and check the release, then start a single instance.

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python wager_backend.py
~~~

## Confirm the update

- `/healthz` should identify `2026.12.31-empiredrop-history-ids`. Check `/readyz` for readable and writable local storage.
- Reload the browser and open **History → EmpireDrop**. The cutoff for the $2,000 race was December 30, 2026 at 7 PM Eastern. Its last included second was 6:59:59 PM EST. Saved results appear without selecting a new race. A pre-close result is labeled as unconfirmed at closing.
- Open **Admin → EmpireDrop → History & IDs** to check the official race ID, player IDs and saved totals. Only signed-in admins can access the full IDs. Verify both race schedules before making any new edits.
- For a missing race, use **Retrieve history** as Superadmin. This operation adds the validated standings to public history, with masked names. It leaves the published schedule, rewards and current leaderboard unchanged.
- Take another full recovery export after retrieving results. A new deployment cannot recover a prior host’s missing local data from the ZIP alone.

## Rollback

Stop this version. Keep a separate copy of its latest data and export, then restore the previous application with its corresponding pre-update data and configuration. Retain any results collected since the update for review before switching back.
