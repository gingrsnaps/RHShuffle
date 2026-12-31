"""Isolated UI fixture: temporary storage and in-process provider responses only.

Run with the normal Python dependencies, then test_ui_browser.cjs in an
installation with Playwright. No production store or provider API is accessed.
"""
import atexit
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wager_backend import create_app
from empiredrop import API_ROOT

history_fixture = '--history' in sys.argv
if history_fixture:
    # Fifteen minutes after the Dec 30 exclusive cutoff, with no next publication.
    patch('time.time', return_value=1798676100).start()

fixture = tempfile.TemporaryDirectory(prefix='redhunllef-ui-')
atexit.register(fixture.cleanup)
with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'browser-fixture-password',
                             'SESSION_COOKIE_SECURE': 'never'}, clear=True):
    app = create_app(Path(fixture.name), testing=True)
rt = app.extensions['runtime']
rt.config.credentials.update(empiredrop_public_key='pk_prod_browser_fixture_not_a_real_key',
                             empiredrop_private_key='sk_prod_browser_fixture_not_a_real_key')
fixture_admin = copy.deepcopy(rt.admin)
fixture_admin['empiredrop_race'] = dict(mode='custom', start_time=1796068800, end_time=1798675200)
fixture_admin['empiredrop_api']['race_slug'] = '2000-code-red-leaderboard-7582tql1zt'
rt.commit(fixture_admin, rt.revision)
rt.providers.shuffle = lambda site: [
    {'username': 'Shuffle Player ' + str(index), 'weightedWagerAmount': str(20000-index*511),
     'wagerAmount': str(30000-index*711), 'campaignCode': 'Red'} for index in range(1, 18)]
rt.check('shuffle')
period = rt.empiredrop._schedule()
iso = lambda value: datetime.fromtimestamp(value, timezone.utc).isoformat().replace('+00:00', 'Z')
race = dict(slug='2000-code-red-leaderboard-7582tql1zt', name='$2000 code red leaderboard', type='WAGER', engine='RANKING',
            start_date=iso(period['start_time']), end_date=iso(period['end_time']-1),
            currency='USD', is_active=True, cache_duration=300, ranks_limit=10)
rows = [dict(rank=index, total=2000000-index*61732, unit='USD',
             user=dict(hash_id='fixture-player-'+str(index), name='Empire Player '+str(index)))
        for index in range(1, 9)]
second_race = {**race, 'slug':'red-next-fixture', 'name':'Red next fixture race',
               'start_date':iso(1796155200), 'end_date':iso(1798761599)}
def provider_response(url):
    if url == API_ROOT:
        return {'races':[race, second_race]}
    if history_fixture and url == API_ROOT + '/autumn-fixture':
        older = {**race, 'slug':'autumn-fixture', 'name':'Autumn standings',
                 'number':1, 'start_date':iso(1793476800), 'end_date':iso(1796068799)}
        earlier = copy.deepcopy(rows[:2])
        for n, row in enumerate(earlier):
            row['user']['hash_id'] = '00Earlier-' + str(n)
        return {'race':older, 'ranking':earlier}
    selected = second_race if url.endswith('/red-next-fixture') else race
    return {'race':selected, 'ranking':copy.deepcopy(rows)}
rt.empiredrop._request = provider_response
rt.empiredrop.check()
if history_fixture:
    rt.empiredrop.retrieve_history('autumn-fixture', rt.admin, rt.revision)

@app.get('/_fixture/restarted-public')
def restarted_public():
    """Reconstruct the runtime from fixture disk without starting any worker."""
    from flask import jsonify
    from runtime import Runtime
    restored = Runtime(rt.config)
    try:
        return jsonify(restored.empiredrop.public())
    finally:
        restored.store.close()

if __name__ == '__main__':
    from werkzeug.serving import make_server
    port = int(os.getenv('UI_FIXTURE_PORT', '8091'))
    server = make_server('127.0.0.1', port, app, threaded=True)
    print(f'UI fixture ready at http://127.0.0.1:{port}', flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        rt.store.close()
