"""Regression tests for RedHunllef v3 FAANG Overhaul (2026.12.19-v3-faang).

Covers admin credential repair/reset, multi-heuristic anomaly guard, sanitized
public EmpireDrop history, Hall of Fame calculations, and manifest integrity.
"""
import copy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from werkzeug.security import check_password_hash, generate_password_hash

from config import Config, RELEASE
from empiredrop import EmpireDropBoard, schedule, scope_id
from race_support import EASTERN
from runtime import Runtime
from storage import Store

try:
    import flask
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

ROOT = Path(__file__).resolve().parents[1]


def at(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=EASTERN).timestamp())


class V3OverhaulTests(unittest.TestCase):
    def test_release_and_manifest_hashes_match(self):
        self.assertEqual(RELEASE, '2026.12.20-v3-final')
        manifest = json.loads((ROOT / 'BUILD_MANIFEST.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['release'], RELEASE)
        for rel, expected in manifest['files'].items():
            p = ROOT / rel
            self.assertTrue(p.is_file(), f'Missing file: {rel}')
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), expected, f'Hash mismatch: {rel}')

    def test_bundled_admin_seed_matches_bundled_settings_credentials(self):
        settings = json.loads((ROOT / 'private/settings.json').read_text(encoding='utf-8'))
        seed = json.loads((ROOT / 'private/admin_store.seed.json').read_text(encoding='utf-8'))
        user = settings['superadmin_user']
        pw = settings['admin_bootstrap_pass']
        self.assertIn(user, seed['users'])
        self.assertTrue(check_password_hash(seed['users'][user]['pw_hash'], pw))

    def test_v2_broken_placeholder_password_self_heals_without_data_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'local-dev-bootstrap-only'}, clear=True):
                cfg1 = Config(root)
                st1 = Store(cfg1)
                rev, admin = st1.admin()
                admin['overrides'] = {'KeepMe': '500.00'}
                st1.save(admin, rev)
                st1.close()

            with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'MyRealAdminPass123!'}, clear=True):
                cfg2 = Config(root)
                st2 = Store(cfg2)
                self.addCleanup(st2.close)
                _, healed = st2.admin()
                self.assertEqual(healed['overrides'], {'KeepMe': '500.00'})
                self.assertTrue(check_password_hash(healed['users'][cfg2.superadmin]['pw_hash'], 'MyRealAdminPass123!'))

    def test_explicit_reset_flag_and_cli_reset_preserve_all_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'InitialPass1234'}, clear=True):
                st = Store(Config(root))
                st.close()
            with patch.dict(os.environ, {
                'APP_ENV': 'test',
                'ADMIN_BOOTSTRAP_PASS': 'ResetViaEnv1234!',
                'RESET_BOOTSTRAP_PASSWORD': '1',
            }, clear=True):
                st2 = Store(Config(root))
                self.addCleanup(st2.close)
                _, admin = st2.admin()
                self.assertTrue(check_password_hash(admin['users']['gingrsnaps']['pw_hash'], 'ResetViaEnv1234!'))
                st2.reset_superadmin_password('CliResetPass9999!')
                _, admin2 = st2.admin()
                self.assertTrue(check_password_hash(admin2['users']['gingrsnaps']['pw_hash'], 'CliResetPass9999!'))

    def test_anomaly_guard_blocks_zero_wipeout_and_large_mid_race_drop(self):
        now = at('2026-11-29T12:00')
        players = [
            {'username': f'Player{i:02}', 'weightedWagerAmount': str(2000 - i * 100),
             'wagerAmount': str(4000 - i * 100), 'campaignCode': 'Red'}
            for i in range(1, 8)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {
                'APP_ENV': 'test',
                'ADMIN_BOOTSTRAP_PASS': 'synthetic-test-pass',
                'SHUFFLE_ANOMALY_GUARD': '1',
            }, clear=True), patch('time.time', side_effect=lambda: now):
                cfg = Config(Path(tmp))
                rt = Runtime(cfg)
                self.addCleanup(rt.store.close)
                rt.providers = Mock()
                rt.providers.last_http_status.return_value = 200
                rt.providers.shuffle.return_value = copy.deepcopy(players)
                self.assertEqual(rt.check('shuffle'), 0)
                confirmed = copy.deepcopy(rt.shuffle['rows'])

                # 1) Zero-record wipeout
                rt.providers.shuffle.return_value = []
                self.assertGreaterEqual(rt.check('shuffle'), 90)
                self.assertEqual(rt.shuffle['rows'], confirmed)
                self.assertEqual(rt.jobs['shuffle']['error_kind'], 'anomaly')

                # 2) Sudden >35% total wager regression mid-cycle
                shrunk = [{'username': f'Player{i:02}', 'weightedWagerAmount': '10.00',
                           'wagerAmount': '10.00', 'campaignCode': 'Red'} for i in range(1, 8)]
                rt.providers.shuffle.return_value = shrunk
                self.assertGreaterEqual(rt.check('shuffle'), 90)
                self.assertEqual(rt.shuffle['rows'], confirmed)
                self.assertEqual(rt.jobs['shuffle']['error_kind'], 'anomaly')

    def test_public_empire_history_masks_names_and_strips_provider_ids(self):
        now = at('2026-12-01T12:00')
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'synthetic-only'}, clear=True),                  patch('time.time', side_effect=lambda: now):
                cfg = Config(Path(tmp))
                st = Store(cfg)
                self.addCleanup(st.close)
                _, admin = st.admin()
                period = schedule(admin, now)
                snap = dict(
                    scope=scope_id(period), race_slug='archived-ed-race', source_signature='a'*64,
                    start_time=period['start_time'], end_time=period['end_time'],
                    updated_at=now - 10, attempt_at=now - 10, currency='USD', source_currency='USD',
                    provider_name='Archived EmpireDrop', source_mode='selected_race',
                    rows=[dict(rank=1, source_rank=1, username='SecretHighRoller',
                               provider_id='hash-secret-999', wager='$5,432.10')],
                )
                with st.connection(transaction=True) as conn:
                    st.archive_empire_in(conn, snap, admin)
                pub = st.public_empire_history()
                self.assertEqual(len(pub), 1)
                dumped = json.dumps(pub)
                self.assertNotIn('SecretHighRoller', dumped)
                self.assertNotIn('hash-secret-999', dumped)
                self.assertNotIn('provider_id', dumped)
                self.assertEqual(pub[0]['rows'][0]['username'], 'Se******')

    def test_new_v3_assets_and_templates_exist(self):
        for rel in (
            'static/v3-experience.js',
            'static/admin-v3.js',
            'static/manifest.json',
            'Dockerfile',
            'docker-compose.yml',
            '.github/workflows/ci.yml',
            'private/settings.example.json',
        ):
            self.assertTrue((ROOT / rel).is_file(), f'Missing asset: {rel}')



    def test_shuffle_timeout_retries_once_with_45s_allowance(self):
        from integrations import Providers, ProviderError
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'APP_ENV': 'test', 'SHUFFLE_API_KEY': 'test-key'}, clear=True):
                cfg = Config(Path(tmp))
                prov = Providers(cfg)
                calls = []
                def fake_req(method, url, service, *, read_timeout=20, **kwargs):
                    calls.append(read_timeout)
                    if len(calls) == 1:
                        raise ProviderError('Shuffle timed out', kind='timeout')
                    return [{'username': 'FastPlayer', 'weightedWagerAmount': '500', 'campaignCode': 'Red'}]
                prov.request = fake_req
                site = {'start_time': 1000, 'end_time': int(at('2026-12-30T18:00'))}
                with patch('integrations.time.time', return_value=at('2026-12-19T12:00')):
                    rows = prov.shuffle(site)
                self.assertEqual(calls, [20, 45])
                self.assertEqual(len(rows), 1)

    def test_manual_refresh_clears_timeout_cooldown_but_preserves_429(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'synthetic-only'}, clear=True):
                rt = Runtime(Config(Path(tmp)))
                self.addCleanup(rt.store.close)
                rt.jobs['shuffle'].update(not_before=999999999, retry_after=0, http_status=None, error_kind='timeout')
                rt.request_refresh('shuffle')
                self.assertEqual(rt.jobs['shuffle']['not_before'], 0)

                rt.jobs['shuffle'].update(not_before=999999999, retry_after=240, http_status=429, error_kind='rate_limit')
                rt.request_refresh('shuffle')
                self.assertEqual(rt.jobs['shuffle']['not_before'], 999999999)

    def test_health_view_surfaces_exact_shuffle_error_reason(self):
        from telemetry import Measurements, health_view
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'synthetic-only'}, clear=True):
                rt = Runtime(Config(Path(tmp)))
                self.addCleanup(rt.store.close)
                rt.jobs['shuffle'].update(error='Shuffle timed out; retrying automatically.', http_status=504)
                view = health_view(rt, Measurements(), rt.status())
                sh = next(c for c in view['components'] if c['key'] == 'shuffle')
                self.assertIn('Shuffle timed out', sh['detail'])
                self.assertIn('504', sh['detail'])



    def test_calculator_removed_and_both_provider_prizes_preserved_on_boot(self):
        idx_html = (ROOT / 'templates/index.html').read_text(encoding='utf-8')
        self.assertNotIn('shuffleSimulator', idx_html)
        self.assertNotIn('RTP &amp; Target-Rank Wager Simulator', idx_html)
        self.assertNotIn('simTargetRank', idx_html)

        # Simulate a fresh start with the bundled private/ folder in an isolated temp dir
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            shutil.copytree(ROOT / 'private', dest / 'private')
            with patch.dict(os.environ, {'APP_ENV': 'test'}, clear=True):
                cfg = Config(dest)
                rt = Runtime(cfg)
                self.addCleanup(rt.store.close)
                pub = rt.public()
                # Shuffle prizes: $5,000.00 exact split
                self.assertEqual(pub['site']['total_prize'], '$5,000.00')
                self.assertEqual(pub['site']['prizes']['1'], '1800.0')
                self.assertEqual(pub['site']['prizes']['2'], '1200.0')
                self.assertEqual(pub['site']['prizes']['3'], '800.0')
                self.assertEqual(pub['site']['prizes']['4'], '450.0')
                self.assertEqual(pub['site']['prizes']['15'], '20.0')
                # EmpireDrop prizes: $2,000.00 exact Top-10 split
                ed_pool = pub['empiredrop']['prize_pool']
                self.assertTrue(ed_pool['announced'])
                self.assertTrue(ed_pool['rewards_configured'])
                self.assertEqual(ed_pool['formatted'], '$2,000.00')
                self.assertEqual(ed_pool['rewards'], {
                    '1': '$1,000.00', '2': '$450.00', '3': '$200.00',
                    '4': '$125.00', '5': '$75.00', '6': '$50.00',
                    '7': '$25.00', '8': '$25.00', '9': '$25.00', '10': '$25.00',
                })



    def test_v3_refined_cleanups_no_search_bars_theme_tz_sync_and_se_badges(self):
        idx = (ROOT / 'templates/index.html').read_text(encoding='utf-8')
        v3js = (ROOT / 'static/v3-experience.js').read_text(encoding='utf-8')
        dual = (ROOT / 'static/dual-modern.css').read_text(encoding='utf-8')
        ds = (ROOT / 'static/design-system.css').read_text(encoding='utf-8')

        # S and E monograms restored
        self.assertIn('<span class="sponsor-symbol" aria-hidden="true">S</span>', idx)
        self.assertIn('<span class="sponsor-symbol" aria-hidden="true">E</span>', idx)
        # Aligned "Use code RED" without "Copy" text
        self.assertIn('Use code RED', idx)
        self.assertNotIn('Use code: RED · Copy', idx)
        # No red status/wager/progress bars
        self.assertNotIn('race-progress-fill', idx)
        self.assertNotIn('--bar-pct', dual)
        self.assertNotIn('--bar-pct', v3js)
        self.assertNotIn('podium-meter', dual)
        self.assertNotIn('podium-meter', v3js)
        # No search, cmdk, theme switcher, timezone toggle, or manual sync button
        for forbidden in ('cmdkTrigger', 'playerSearchInput', 'timezoneToggle', 'manualSyncBtn', 'themeCycleBtn', 'historyPlayerFilter'):
            self.assertNotIn(forbidden, v3js, f'Removed feature still present: {forbidden}')
        self.assertNotIn('data-theme="light"', ds)
        # No 'leading by' or 'behind by' delta text on positions
        for forbidden_delta in ('podium-delta', 'Leading #2 by', 'behind #1'):
            self.assertNotIn(forbidden_delta, v3js)
            self.assertNotIn(forbidden_delta, dual)


@unittest.skipUnless(HAS_FLASK, 'Install Flask/Waitress dependencies to run HTTP v3 tests')
class V3HTTPTests(unittest.TestCase):
    def setUp(self):
        from wager_backend import create_app
        self.clock = patch('time.time', return_value=1796126400)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'TestPass1234!'}, clear=True):
            self.app = create_app(Path(self.temp.name), testing=True)
        self.addCleanup(self.app.extensions['runtime'].store.close)
        self.client = self.app.test_client()

    def test_real_login_post_succeeds_over_http_localhost(self):
        get_login = self.client.get('/admin/login', base_url='http://localhost:8080')
        self.assertEqual(get_login.status_code, 200)
        with self.client.session_transaction() as sess:
            csrf_token = sess['csrf']
        post = self.client.post('/admin/login', base_url='http://localhost:8080', data={
            'csrf': csrf_token, 'username': 'gingrsnaps', 'password': 'TestPass1234!',
        })
        self.assertEqual(post.status_code, 303)
        admin_page = self.client.get('/admin?tab=overview', base_url='http://localhost:8080')
        self.assertEqual(admin_page.status_code, 200)
        self.assertIn('admin-sidebar', admin_page.text)

    def test_public_v3_features_and_history_etag(self):
        home = self.client.get('/')
        self.assertEqual(home.status_code, 200)
        self.assertNotIn('shuffleSimulator', home.text)
        self.assertIn('kickLiveBar', home.text)
        self.assertIn('v3-experience.js', home.text)
        self.assertIn('player.kick.com', home.headers.get('Content-Security-Policy', ''))

        hist = self.client.get('/history-state')
        self.assertEqual(hist.status_code, 200)
        self.assertIn('ETag', hist.headers)
        cond = self.client.get('/history-state', headers={'If-None-Match': hist.headers['ETag']})
        self.assertEqual(cond.status_code, 304)

        ed_api = self.client.get('/api/v1/history/empiredrop')
        self.assertEqual(ed_api.status_code, 200)
        self.assertIn('records', ed_api.json)


if __name__ == '__main__':
    unittest.main()
