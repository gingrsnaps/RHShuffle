# RedHunllef Wager Race

**Full project · 2026.12.31-empiredrop-history-ids**

This folder includes the prior manual Shuffle schedule, Top 15 admin tables, Shuffle history, EmpireDrop reward editor, and the new EmpireDrop history and ID tools. No previous patch is required.

## Keep your saved results

Before updating an existing installation, download the **full private recovery export** in Admin → Settings and follow [UPDATE.md](UPDATE.md). Keep the server’s current data and private configuration. This package contains the earlier private setup files. Live results and later account changes belong to your installation.

From inside the extracted `redhunllef/` folder run the following commands.

~~~bash
python -m pip install -r requirements.txt
python wager_backend.py --check
python wager_backend.py
~~~

## Find the completed race

- **Public** → choose EmpireDrop, then History. You can also open `/history?provider=empiredrop`. Confirmed standings become available at the end of the period without changing the selected race.
- **Admin** → EmpireDrop → History & IDs. Search by race name, race ID, player name or EmpireDrop user ID. Select **Copy ID** beside the desired player. The official race ID appears above the table.
- **Missing results or IDs** → as Superadmin, select **Use $2,000 race · Nov 30 – Dec 30, 2026** and then **Retrieve history**. For another finished race, paste its exact official Code Red race link or slug instead. The server saves verified results to public history and leaves both published boards and the draft unchanged.

Retrieval depends on the partner API still returning rankings with user IDs. If an ID is unavailable, the row says so. Keep any older full recovery exports that contain those IDs. Take another private export after a successful retrieval.

See [README.md](README.md) for behavior and [VALIDATION.md](VALIDATION.md) for the checks run on this version.
