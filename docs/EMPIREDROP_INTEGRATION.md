# EmpireDrop integration — RedHunllef

## What is installed

- RedHunllef remains a **single Python process** (`python wager_backend.py`), single JSON state store, separate asynchronous Shuffle, Kick, completed-history and EmpireDrop checkers.
- Public home page displays the two distinct sponsor links and switches between separate Shuffle and EmpireDrop **Top 15** boards. EmpireDrop uses `https://empiredrop.com/c/red`, affiliate code **red**.
- Admin signs in at `/admin` and uses **Overview**, **Shuffle**, and **EmpireDrop** as separate tabs. EmpireDrop's own tab has private full names, health/check status, manual check, and Superadmin-only API contract configuration.
- The public API includes only masked names and normalized wager values. No API credential, full EmpireDrop name, password, or admin status is sent publicly.
- `private/settings.json` contains the keys in the code package by explicit request. **This archive is private**; never push to public source control or distribute backups containing credentials.

## Blocking limitation

The public EmpireDrop affiliate pages document affiliate links and an account dashboard, but they **do not publish** the authenticated endpoint path, signature/header contract, or wager response schema. A third-party platform integration reports both public and private keys are used, but does not publish the requests themselves. This release refuses to guess the endpoint or send secrets to guessed hosts. The URL ships blank; the EmpireDrop tab displays a transparent unavailable state until you enter official documentation details.

To connect, ask EmpireDrop support for the authenticated *per-referral wager* endpoint, supported public/private key header/signature scheme, referral code filter, timestamps/time zone, pagination, units/currency, and response fields. In **Admin → EmpireDrop**, fill those verified values and save. The provider requests only official `empiredrop.com` HTTPS hosts and never follows redirects. The code uses two headers for credentials; if EmpireDrop instead requires request signing, the `fetch()` implementation needs an **officially documented** signing method before live usage.

## Source isolation & scheduling

- The EmpireDrop worker stores its last verified private leaderboard only in `live.empiredrop` and never in `live.shuffle`. Both use the existing race window dates, but user records, rules and prizes remain separate.
- Every HTTP response is capped at 4 MiB. Requests time out and do not follow redirects. No credentials are sent from JS.
- Only wager fields are accepted; **affiliate earnings, deposits and commission values are not wagers**. A response must prove code `red` on each row unless its official endpoint contract is explicitly configured as code-scoped.
- All live checks run once per minute (the admin EmpireDrop panel also polls its protected status every minute), with server-side manual requests rate-limited; a provider failure retains only same-race last-good rows.
- The existing 15-prize Shuffle schedule does **not** promise a payout to EmpireDrop players.

## Deployment

1. Back up `data/state.json` and download a private recovery checkpoint before replacing App Platform containers.
2. Keep `private/settings.json` private; deploy using one app instance and `python wager_backend.py`.
3. Sign in `/admin?tab=empiredrop`, verify the integration configuration, and trigger a check once official API details are available.
4. Open the main home page and switch to **EmpireDrop Top 15**. Verify player totals against the provider's private dashboard.
5. Run `python -m unittest discover -s tests -p 'test_*.py'` from the project root. Tests use synthetic data and never contact EmpireDrop.

## Credential caution

Keys pasted into a chat or shipped in an archive can be copied. Rotate the private key before production if possible. If the file is committed to GitHub, revoke that credential and scrub it from git history.
