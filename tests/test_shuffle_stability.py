"""Behavioral regression checks for the live Shuffle path and durable settings.

Uses a real temporary JSON store, synthetic account fixtures, and controlled
provider replies. No production account material, external HTTP traffic, or
background threads. The legacy fixture reproduces an unkeyed August snapshot
beside November race dates without including the user's records.
"""
import copy
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from config import Config, INTERVAL
from integrations import ProviderError, Providers
from race import calculate, empty, freshness, normalize, rank
from race_support import (EASTERN, LEGACY_BUNDLED_SHUFFLE, canonical_site,
                          race_key, shuffle_week, validate_site)
from runtime import Runtime
from storage import Conflict, Store
from store_schema import CALENDAR_MIGRATION, upgrade_store


def at(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=EASTERN).timestamp())


NOW = at('2026-11-29T12:00')
REPLIES = [
    {'username': 'AlphaPlayer', 'weightedWagerAmount': '100.25',
     'wagerAmount': '200.50', 'campaignCode': 'Red'},
    {'username': 'BetaPlayer', 'weightedWagerAmount': '80.00',
     'wagerAmount': '400.00', 'campaignCode': 'RED'},
]


class StoreFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {'APP_ENV': 'test',
                              'ADMIN_BOOTSTRAP_PASS': 'local-test-password'}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.now = NOW
        self.clock = patch('time.time', side_effect=lambda: self.now)
        self.clock.start(); self.addCleanup(self.clock.stop)
        self.config = Config(Path(self.temp.name))

    def runtime(self):
        rt = Runtime(self.config)
        self.addCleanup(rt.store.close)
        rt.providers = Mock()
        rt.providers.shuffle.return_value = copy.deepcopy(REPLIES)
        rt.providers.last_http_status.return_value = 200
        return rt


class RecommendedDefaultsTests(StoreFixture):
    def test_cadence_agrees_in_config_saved_validation_and_public_feed(self):
        rt = self.runtime()
        self.assertEqual(INTERVAL, 90)
        self.assertEqual(self.config.site['refresh_seconds'], 90)
        self.assertEqual(rt.admin['site_settings']['refresh_seconds'], 90)
        public = rt.public()
        self.assertEqual(public['interval'], 90)
        self.assertEqual(public['site']['refresh_seconds'], 90)
        self.assertEqual(validate_site(rt.admin['site_settings']), {})

    def test_old_sixty_second_saved_value_migrates_to_ninety(self):
        old = {**self.config.site, 'refresh_seconds': 60}
        canonical = canonical_site(old, self.config.site)
        self.assertEqual(canonical['refresh_seconds'], 90)
        self.assertIn('refresh_seconds', validate_site(old))
        self.assertNotIn('refresh_seconds', validate_site(canonical))

    def test_empire_configuration_cannot_revive_obsolete_adapter(self):
        self.config.root.joinpath('settings.json').write_text(json.dumps({
            'empiredrop_api_url': 'https://api.empiredrop.com/api/v1/race/affiliates/old',
            'empiredrop_wager_divisor': '1', 'empiredrop_currency': 'EUR',
            'empiredrop_start_param': 'startTime', 'empiredrop_race_slug': 'november-race'}))
        config = Config(self.config.root)
        self.assertEqual(config.empiredrop, {
            'api_url': 'https://api.empiredrop.com/api/v1/affiliate-partner/races',
            'race_slug': 'november-race', 'currency': 'USD'})
        self.assertEqual((config.endpoint, config.aggregation, config.raw_fallback),
                         ('wager', 'sum', False))


class ShuffleRequestTests(StoreFixture):
    def test_active_window_is_capped_at_now_and_weighted_amounts_stay_exact(self):
        config = self.config
        config.credentials['shuffle_api_key'] = 'test-key-only'
        source = Providers(config)
        source.request = Mock(return_value={'data': copy.deepcopy(REPLIES)})
        rows = source.shuffle(config.site)
        args, kwargs = source.request.call_args
        self.assertEqual(args[:3], ('GET', 'https://affiliate.shuffle.com/wager/test-key-only', 'Shuffle'))
        self.assertEqual(kwargs['params'], {'startTime': config.site['start_time'], 'endTime': NOW})
        self.assertEqual(kwargs['read_timeout'], 20)
        normalized = normalize(rows, config.site)
        ranked, _, _ = rank(normalized['source'], {}, config.aggregation)
        self.assertEqual(ranked[0]['weighted_wager'], '100.25')
        self.assertEqual(ranked[0]['raw_wager'], '200.50')
        self.assertEqual(ranked[0]['wager'], '$100.25')

    def test_completed_window_keeps_exact_cutoff_and_bounded_longer_timeout(self):
        self.config.credentials['shuffle_api_key'] = 'test-key-only'
        source = Providers(self.config)
        source.request = Mock(return_value=[])
        site = {**self.config.site, 'end_time': NOW - 1}
        source.shuffle(site)
        self.assertEqual(source.request.call_args.kwargs['params']['endTime'], NOW - 1)
        self.assertEqual(source.request.call_args.kwargs['read_timeout'], 45)

    def test_missing_weighted_amount_never_silently_becomes_raw_wager(self):
        with self.assertRaisesRegex(ValueError, 'no usable race records'):
            normalize([{'username': 'AlphaPlayer', 'wagerAmount': '1000'}], self.config.site)

    def test_malformed_provider_envelope_does_not_count_as_empty_success(self):
        self.config.credentials['shuffle_api_key'] = 'test-key-only'
        source = Providers(self.config)
        source.request = Mock(return_value={'error': 'not a leaderboard'})
        with self.assertRaises(ProviderError) as caught:
            source.shuffle(self.config.site)
        self.assertEqual(caught.exception.kind, 'format')

    def test_nonfinite_or_negative_weighted_totals_cannot_enter_rankings(self):
        for invalid in ('NaN', 'Infinity', '-1', True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                normalize([{'username': 'AlphaPlayer', 'weightedWagerAmount': invalid}], self.config.site)


class ShuffleRuntimeTests(StoreFixture):
    def test_success_is_persisted_and_failure_retains_confirmed_current_rows(self):
        rt = self.runtime()
        self.assertEqual(rt.check('shuffle'), 0)
        confirmed = copy.deepcopy(rt.shuffle)
        self.now += 90
        rt.providers.shuffle.side_effect = ProviderError('Temporary provider failure', kind='connection')
        self.assertEqual(rt.check('shuffle'), 90)
        self.assertEqual(rt.shuffle['rows'], confirmed['rows'])
        self.assertEqual(rt.shuffle['updated_at'], confirmed['updated_at'])
        self.assertEqual(rt.shuffle['attempt_at'], self.now)
        self.assertEqual(rt.store.live('shuffle')['rows'], confirmed['rows'])
        self.assertEqual(rt.jobs['shuffle']['error_kind'], 'connection')
        self.assertEqual(freshness(rt.shuffle)['state'], 'delayed')

    def test_unchanged_valid_reply_is_still_a_new_successful_confirmation(self):
        rt = self.runtime()
        rt.check('shuffle')
        changed = rt.shuffle['changed_at']
        self.now += 90
        rt.check('shuffle')
        self.assertEqual(rt.shuffle['updated_at'], self.now)
        self.assertEqual(rt.shuffle['changed_at'], changed)
        self.assertEqual(rt.jobs['shuffle']['result'], 'unchanged')
        self.assertEqual(freshness(rt.shuffle)['state'], 'current')

    def test_longer_inflight_check_is_not_marked_stale_after_only_two_intervals(self):
        self.assertEqual(freshness({'updated_at': NOW - 181})['state'], 'current')
        self.assertEqual(freshness({'updated_at': NOW - 271})['state'], 'delayed')

    def test_old_success_cannot_publish_after_admin_changes_the_window(self):
        rt = self.runtime()
        old_start = rt.admin['site_settings']['start_time']

        def interrupted(_):
            candidate = copy.deepcopy(rt.admin)
            candidate['site_settings']['start_time'] += 3600
            candidate['shuffle_weekly'] = False
            rt.commit(candidate, rt.revision, snapshot=empty(candidate['site_settings']))
            return copy.deepcopy(REPLIES)

        rt.providers.shuffle.side_effect = interrupted
        rt.check('shuffle')
        self.assertEqual(rt.admin['site_settings']['start_time'], old_start + 3600)
        self.assertEqual(rt.shuffle['rows'], [])
        self.assertEqual(rt.store.live('shuffle')['key'], race_key(rt.admin['site_settings']))
        self.assertEqual(rt.jobs['shuffle']['result'], 'superseded')
        self.assertTrue(rt.events['shuffle'].is_set())

    def test_late_sync_read_never_reverts_newer_admin_commit(self):
        rt = self.runtime()
        original = rt.store.read_service

        def read_then_commit(service):
            captured = original(service)
            candidate = copy.deepcopy(rt.admin)
            candidate['site_settings']['race_description'] = 'Newest saved description'
            rt.commit(candidate, rt.revision)
            return captured

        with patch.object(rt.store, 'read_service', side_effect=read_then_commit):
            revision, admin = rt.sync()
        self.assertEqual(revision, rt.store.admin()[0])
        self.assertEqual(admin['site_settings']['race_description'], 'Newest saved description')

    def test_coherent_same_revision_external_provider_cache_becomes_visible(self):
        rt = self.runtime()
        fresh = calculate({**empty(rt.admin['site_settings']),
                           **normalize(REPLIES, rt.admin['site_settings']),
                           'updated_at': NOW, 'attempt_at': NOW}, rt.admin, self.config)
        rt.store.publish('shuffle', fresh, rt.revision)
        rt.sync()
        self.assertEqual(rt.shuffle['rows'], fresh['rows'])

    def test_rate_limit_survives_refresh_request_without_changing_baseline(self):
        rt = self.runtime()
        rt.providers.shuffle.side_effect = ProviderError('Rate limited', retry_after=240,
                                                       status=429, kind='rate_limit')
        self.assertEqual(rt.check('shuffle'), 240)
        self.assertEqual(rt.jobs['shuffle']['retry_after'], 240)
        receipt = rt.request_refresh('shuffle')
        self.assertEqual(receipt['requests']['shuffle'], 1)
        self.assertEqual(INTERVAL, 90)


class DurableMigrationTests(StoreFixture):
    def test_legacy_unkeyed_seed_keeps_accounts_and_archives_pre_race_wagers(self):
        seed = Path(__file__).resolve().parent / 'fixtures' / 'legacy_seed.json'
        original = json.loads(seed.read_text(encoding='utf-8'))
        self.assertIsNone(original['leaderboard_snapshots'].get('race_key'))
        self.assertLess(original['leaderboard_snapshots']['updated_at'],
                        original['site_settings']['start_time'])
        self.config.seed.parent.mkdir(parents=True, exist_ok=True)
        self.config.seed.write_text(json.dumps(original), encoding='utf-8')
        st = Store(self.config)
        revision, stored = st.admin()
        self.assertEqual(set(stored['users']), set(original['users']))
        for username, record in original['users'].items():
            self.assertTrue(all(stored['users'][username].get(k) == v for k, v in record.items()),
                            'Existing account fields must be preserved.')
        self.assertEqual(stored['secret_key'], original['secret_key'])
        self.assertEqual(st.live('shuffle')['rows'], [])
        self.assertEqual(st.live('shuffle')['updated_at'], 0)
        archived = [item for item in stored['detached_snapshots']
                    if item['reason'] == 'snapshot_predates_schedule']
        self.assertEqual(len(archived), 1)
        self.assertTrue(archived[0]['leaderboard_snapshots']['last_top15'] ==
                        original['leaderboard_snapshots']['last_top15'])
        self.assertEqual(Store(self.config).admin()[0], revision)

    def test_full_recovery_export_restores_empire_dates_cache_and_retired_archive(self):
        from wager_backend import create_app
        from empiredrop import scope_id, schedule
        app = create_app(self.config.root, testing=True)
        rt = app.extensions['runtime']
        revision, admin = rt.store.admin()
        admin['empiredrop_race'] = {'mode': 'custom', 'start_time': at('2026-11-28T18:00'),
                                  'end_time': at('2026-12-28T18:00')}
        admin['empiredrop_api'] = {'race_slug': 'synthetic-recovery-race'}
        rt.commit(admin, revision)
        empire = {'scope': scope_id(schedule(admin)), 'source_signature': rt.empiredrop._signature(),
                  'source_mode': 'selected_race', 'race_slug': 'synthetic-recovery-race',
                  'currency': 'USD', 'source_currency': 'USD', 'updated_at': NOW, 'attempt_at': NOW,
                  'rows': [{'rank': 1, 'source_rank': 1, 'provider_id': 'synthetic-player',
                            'username': 'AlphaPlayer', 'wager': '$123.45', 'native_minor': 12345}]}
        rt.store.publish('empiredrop', empire, rt.revision)
        with rt.store.connection(transaction=True) as state:
            state['retired_gameplay'] = {'boss': {'archived_only': True}}
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(user='gingrsnaps', auth_version=1, csrf='test-csrf')
        response = client.get('/admin/recovery-backup')
        self.assertEqual(response.status_code, 200)
        exported = response.get_json()
        destination = self.config.root / 'recovery-roundtrip'
        config = Config(destination)
        config.recovery.parent.mkdir(parents=True)
        config.recovery.write_text(json.dumps(exported), encoding='utf-8')
        restored = Runtime(config)
        self.assertEqual(restored.admin['empiredrop_race'], admin['empiredrop_race'])
        self.assertEqual(restored.empiredrop._settings()['race_slug'], 'synthetic-recovery-race')
        self.assertEqual(restored.store.live('empiredrop'), empire)
        self.assertEqual(restored.public()['empiredrop']['rows'][0]['wager'], '$123.45')
        self.assertNotIn('empiredrop_saved', restored.admin)
        self.assertNotIn('retired_gameplay', restored.admin)
        with restored.store.connection() as state:
            self.assertEqual(state['retired_gameplay'], {'boss': {'archived_only': True}})
        self.assertEqual(Store(config).live('empiredrop'), empire)

    def test_recovered_empire_copy_never_overwrites_existing_live_snapshot(self):
        st = Store(self.config)
        current = {'scope': 'a'*24, 'rows': [], 'updated_at': NOW, 'attempt_at': NOW}
        recovered = {**current, 'scope': 'b'*24}
        with st.connection(transaction=True) as state:
            state['live']['empiredrop'] = current
            state['admin']['empiredrop_saved'] = recovered
        again = Store(self.config)
        self.assertEqual(again.live('empiredrop'), current)
        _, admin = again.admin()
        self.assertNotIn('empiredrop_saved', admin)
        self.assertTrue(any(item.get('snapshot') == recovered for item in admin['detached_snapshots']))

    def test_invalid_empire_recovery_remains_inert_and_does_not_break_accounts(self):
        st = Store(self.config)
        _, admin = st.admin()
        destination = self.config.root / 'invalid-recovery'
        config = Config(destination)
        config.recovery.parent.mkdir(parents=True)
        invalid = {'scope': 'a'*24, 'updated_at': NOW, 'rows': [{'rank': 1}]}
        admin['empiredrop_saved'] = invalid
        config.recovery.write_text(json.dumps(admin), encoding='utf-8')
        restored = Runtime(config)
        self.assertIsNone(restored.store.live('empiredrop'))
        self.assertEqual(restored.public()['empiredrop']['rows'], [])
        self.assertTrue(any(item.get('snapshot') == invalid and item['reason'] == 'invalid_recovery_cache'
                            for item in restored.admin['detached_snapshots']))
        self.assertEqual(set(restored.admin['users']), set(admin['users']))

    def test_custom_empire_default_dates_remain_custom_across_restarts(self):
        st = Store(self.config)
        revision, admin = st.admin()
        custom = {'mode': 'custom', 'start_time': at('2026-11-28T18:00'),
                  'end_time': at('2026-12-28T18:00')}
        admin['empiredrop_race'] = custom
        st.save(admin, revision)
        for _ in range(3):
            st = Store(self.config)
            self.assertEqual(st.admin()[1]['empiredrop_race'], custom)

    def test_newly_saved_custom_august_dates_are_not_remigrated(self):
        st = Store(self.config)
        revision, admin = st.admin()
        start, end = sorted(LEGACY_BUNDLED_SHUFFLE)[0]
        admin['site_settings'].update(start_time=start, end_time=end)
        admin['shuffle_weekly'] = False
        st.save(admin, revision, snapshot=empty(admin['site_settings']))
        reopened = Store(self.config)
        stored = reopened.admin()[1]
        self.assertEqual((stored['site_settings']['start_time'], stored['site_settings']['end_time']), (start, end))
        self.assertFalse(stored['shuffle_weekly'])

    def test_wrong_legacy_snapshot_key_cannot_prevent_restart_or_relabel_old_rows(self):
        rt = self.runtime(); rt.check('shuffle')
        prior = copy.deepcopy(rt.shuffle)
        with rt.store.connection(transaction=True) as document:
            document['admin']['leaderboard_snapshots'] = {
                'race_key': prior['key'], 'last_top15': prior['rows'][:15],
                'prev_top15': [], 'updated_at': prior['updated_at']}
            document['admin']['site_settings']['start_time'] += 3600
            document['admin']['shuffle_weekly'] = False
        st = Store(self.config)
        revision, admin = st.admin()
        self.assertNotIn('leaderboard_snapshots', admin)
        self.assertEqual(st.live('shuffle')['rows'], [])
        self.assertEqual(st.live('shuffle')['key'], race_key(admin['site_settings']))
        archives = admin['detached_snapshots']
        self.assertTrue(any(item.get('snapshot', {}).get('rows') == prior['rows'] for item in archives))
        self.assertEqual(Store(self.config).admin()[0], revision)
        self.assertTrue(list(self.config.root.joinpath('data', 'recovery').glob('*.json')))

    def test_startup_migration_is_idempotent_and_preserves_account_material(self):
        st = Store(self.config)
        first_revision, first_admin = st.admin()
        for _ in range(3):
            st = Store(self.config)
        revision, admin = st.admin()
        self.assertEqual(revision, first_revision)
        self.assertEqual(admin['users'], first_admin['users'])
        self.assertEqual(admin['secret_key'], first_admin['secret_key'])
        self.assertTrue(admin['migrations'][CALENDAR_MIGRATION])
        self.assertNotIn('leaderboard_snapshots', admin)

    def test_provider_publish_is_atomic_against_admin_revision(self):
        st = Store(self.config)
        before_revision, admin = st.admin()
        st.save(admin, before_revision)
        with self.assertRaises(Conflict):
            st.publish('shuffle', {'key': 'old-settings'}, before_revision)
        self.assertEqual(st.live('shuffle')['key'], race_key(admin['site_settings']))

    def test_overlapping_processes_do_not_run_the_same_provider_job(self):
        first = Store(self.config)
        second = Store(self.config)
        with first.job('shuffle') as primary:
            self.assertTrue(primary)
            with second.job('shuffle') as overlap:
                self.assertFalse(overlap)
            with second.job('kick') as independent:
                self.assertTrue(independent)
        with second.job('shuffle') as later:
            self.assertTrue(later)

    def test_expired_shuffle_and_empire_dates_stay_saved_across_sync_and_restart(self):
        rt = self.runtime(); rt.check('shuffle')
        original = copy.deepcopy(rt.admin['empiredrop_race'])
        saved_site = copy.deepcopy(rt.admin['site_settings'])
        saved_rows = copy.deepcopy(rt.shuffle['rows'])
        saved_history = copy.deepcopy(rt.admin['race_history'])
        revision = rt.revision
        self.now = at('2026-12-01T18:00')
        rt.sync()
        stored = Store(self.config).admin()[1]
        self.assertEqual(stored['empiredrop_race'], original)
        self.assertEqual(stored['site_settings'], saved_site)
        self.assertEqual(stored['race_history'], saved_history)
        self.assertEqual(rt.shuffle['rows'], saved_rows)
        self.assertEqual(rt.revision, revision)


if __name__ == '__main__':
    unittest.main()
