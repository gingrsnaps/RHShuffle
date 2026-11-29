# Updating

1. Export an admin recovery checkpoint from the currently running instance.
2. Confirm production `data/state.json` is copied off-server.
3. Replace source files, preserving the **existing** production state and private settings.
4. Check dependencies and run tests. Start only one `wager_backend.py` process.
5. Verify `/healthz`, `/readyz`, `/admin`, both public leaderboard tabs, and saved provider schedules.
6. A successful write on DigitalOcean App Platform does not survive redeployment without durable storage.
