# Start Here

1. Back up any live `data/state.json` and private recovery export before replacing a deployed version.
2. Copy the release files into your project directory; **do not replace newer production state with the bundled file**.
3. `python -m pip install -r requirements.txt`
4. `python wager_backend.py --check`
5. `python -m unittest discover -s tests -p 'test_*.py' -v`
6. `python wager_backend.py`
7. Open `/admin` to check both provider tabs and verify saved dates.

This application runs only Shuffle and EmpireDrop wager races. The legacy Community Boss and RedPoints arcade are retired. Referral code for EmpireDrop remains `red`.

DigitalOcean App Platform uses ephemeral local disk; use a persistent host if admin settings must survive redeploys without external state storage.
