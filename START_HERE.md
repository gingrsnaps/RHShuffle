# Start here — uniform interface overhaul

**Release: 2026.12.02-shuffle-manual-history**

For an existing installation, use **RedHunllef_Uniform_UI_Overhaul_Update.zip**. Export a private recovery checkpoint and extract the update into a clean application folder. Stop the old process, then copy its current data/, private/, settings.json, and integrations.json into the new folder. Retain the previous folder for rollback and keep the same deployment environment settings. Using a clean folder prevents retired files from older releases being carried forward.

For a new installation, use **RedHunllef_Uniform_UI_Overhaul_Full_Project.zip**. Bring a current private/recovery.seed.json if restoring existing progress. Runtime state is not bundled.

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python wager_backend.py
~~~

The new race is https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt. Its current window is **Nov 30, 2026, 3 PM Eastern → Dec 30, 2026, 7 PM Eastern**, with native USD ranking and ten positions.

Untouched old automatic/monthly defaults adopt that race once. Deliberate custom settings remain intact. To adopt the new race from an existing custom configuration, open Admin → EmpireDrop → Choose another race or reset the draft → **Use current Red race**, then **Validate draft → Publish verified race**.

A monthly reset prepares a draft; it does not silently replace this current custom race. Shuffle keeps its exact saved Eastern dates until you review and publish another period. The Tuesday 6 PM shortcut only fills a draft.

Read README.md for behavior, UPDATE.md for recovery, CHANGES.md for the implemented fixes, and VALIDATION.md for the executed checks.

## What changed in this version

Both public boards now use matching countdown, prize, podium, status, and table layouts. History and sign-in use the same visual system. The admin panel has clearer navigation, readable controls, direct section links, matching provider summaries, and EmpireDrop search by full name or user ID. Existing settings and stored data remain intact.

## User IDs

Open **Admin → EmpireDrop**. Published standings show the full EmpireDrop user ID beneath each player's name, with **Copy ID**. After validating a draft, expand **Preview players & user IDs** to review the same identifiers before publishing. Saved race history includes IDs that were present when the results were recorded. A missing legacy ID is labeled **ID not available**. This display update requires no reset or new configuration.

## Prize correction

The current EmpireDrop card shows the **$2,000.00 USD prize pool** immediately. To configure the ten placement rewards, open Admin → EmpireDrop, enter all ten USD values (0 for unpaid places), review the allocation total, validate, and publish. The configured rewards must total the announced pool. They appear on the public podium and table and survive restart and recovery.

The individual USD allocation is intentionally unannounced until set in admin. Provider raw prize amounts use a separate currency and are not copied into dollar fields. See docs/PRIZES_AND_ADMIN.md for the complete behavior.
