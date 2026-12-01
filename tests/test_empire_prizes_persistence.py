"""Source-bound EmpireDrop announcements survive atomic saves and recovery.

Synthetic USD pools/rewards and temporary JSON state only. No provider network
requests, production credentials, source fixtures or account hashes are used.
"""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from config import Config, INTERVAL
from empiredrop import (CURRENT_RACE_SLUG, VERIFIED_CURRENT_RACE, prize_announcement,
                        prize_public, schedule, scope_id, EmpireDropBoard)
from integrations import ProviderError
from presentation import admin_fingerprint
from storage import Conflict, Store


NOW = 1796144400
FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'legacy_seed.json'


class EmpirePrizePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {'APP_ENV': 'test',
                              'ADMIN_BOOTSTRAP_PASS': 'synthetic-only'}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.now = NOW
        self.clock = patch('time.time', side_effect=lambda: self.now)
        self.clock.start(); self.addCleanup(self.clock.stop)
        self.config = Config(Path(self.temp.name))
        self.config.seed.parent.mkdir(parents=True, exist_ok=True)
        self.config.seed.write_text(FIXTURE.read_text(encoding='utf-8'), encoding='utf-8')
        self.store = Store(self.config)
        self.addCleanup(self.store.close)

    def terms(self, *, slug=CURRENT_RACE_SLUG, start=None, end=None, pool=200000, rewards=None):
        return dict(race_slug=slug, start_time=start or VERIFIED_CURRENT_RACE['start_time'],
                    end_time=end or VERIFIED_CURRENT_RACE['end_time'], currency='USD',
                    pool_minor=pool, basis='admin_announced', rewards_minor=rewards or {})

    def snapshot(self, admin=None, *, include_prizes=True):
        admin = admin or self.store.admin()[1]
        period = schedule(admin)
        slug = admin['empiredrop_api']['race_slug']
        value = dict(scope=scope_id(period), race_slug=slug, source_signature='3'*64,
                     start_time=period['start_time'], end_time=period['end_time'],
                     updated_at=self.now, attempt_at=self.now, currency='USD', source_currency='USD',
                     provider_rows_limit=10, rows=[dict(rank=1, source_rank=1,
                         username='SyntheticPlayer', wager='$12.00', provider_id='synthetic-player')],
                     error='', error_kind='')
        if include_prizes:
            value['prize_announcement'] = prize_announcement(admin, period, slug)
        return value

    def restored_store(self, exported):
        config = Config(Path(self.temp.name) / 'recovered')
        config.recovery.parent.mkdir(parents=True, exist_ok=True)
        config.recovery.write_text(json.dumps(exported), encoding='utf-8')
        restored = Store(config)
        self.addCleanup(restored.close)
        return restored

    def export(self):
        with self.store.connection() as doc:
            value = copy.deepcopy(doc['admin'])
            value['empiredrop_saved'] = copy.deepcopy(doc['live'].get('empiredrop'))
            value['empiredrop_history'] = copy.deepcopy(doc['empiredrop_history'])
        return value

    def test_current_default_is_scoped_and_does_not_invent_placement_rewards(self):
        revision, admin = self.store.admin()
        announced = prize_announcement(admin)
        self.assertEqual(announced['pool_minor'], 200000)
        self.assertEqual(announced.get('rewards_minor', {}), {})
        self.assertEqual(prize_announcement(Store(self.config).admin()[1]), announced)
        admin['empiredrop_race']['start_time'] += 3600
        admin['empiredrop_race']['end_time'] += 3600
        self.store.save(admin, revision)
        self.assertEqual(prize_announcement(Store(self.config).admin()[1]), {})
        self.assertEqual(prize_announcement(self.store.admin()[1], VERIFIED_CURRENT_RACE, 'other-race'), {})

    def test_first_provider_failure_saves_diagnostics_and_announced_pool_without_fake_success(self):
        board = EmpireDropBoard(self.config, self.store)
        with patch.object(board, 'fetch_details', side_effect=ProviderError('Synthetic timeout', kind='timeout')):
            result = board.check()
        self.assertEqual(result['error_kind'], 'timeout')
        self.assertEqual(result.get('updated_at', 0), 0)
        self.assertEqual(result['rows'], [])
        self.assertEqual(result['prize_announcement'], {})
        self.assertEqual(Store(self.config).live('empiredrop'), result)
        self.assertEqual(board.public()['prize_pool']['amount'], '2000.00')

    def test_pool_and_all_ten_rewards_survive_save_restart_without_changing_shuffle(self):
        revision, admin = self.store.admin()
        shuffle_site = copy.deepcopy(admin['site_settings'])
        shuffle_live = self.store.live('shuffle')
        terms = self.terms(pool=250000, rewards={str(rank): 25000 for rank in range(1, 11)})
        admin['empiredrop_prizes'] = terms
        value = self.snapshot(admin)
        self.store.save(admin, revision, empire_snapshot=value)
        reopened = Store(self.config)
        self.assertEqual(reopened.admin()[1]['empiredrop_prizes'], terms)
        self.assertEqual(reopened.live('empiredrop')['prize_announcement'], terms)
        self.assertEqual(reopened.admin()[1]['site_settings'], shuffle_site)
        self.assertEqual(reopened.live('shuffle'), shuffle_live)
        self.assertEqual(reopened.admin()[1]['site_settings']['refresh_seconds'], INTERVAL)
        self.assertEqual(INTERVAL, 90)

    def test_explicit_not_announced_and_zero_survive_restart_without_default_reappearing(self):
        for pool in (None, 0):
            with self.subTest(pool=pool):
                revision, admin = self.store.admin()
                admin['empiredrop_prizes'] = self.terms(pool=pool)
                self.store.save(admin, revision, empire_snapshot=self.snapshot(admin))
                restarted = Store(self.config)
                retained = prize_announcement(restarted.admin()[1])
                self.assertEqual(retained['pool_minor'], pool)
                self.assertEqual(prize_public(retained)['announced'], pool is not None)

    def test_invalid_active_prize_settings_never_write_state_or_backup(self):
        revision, admin = self.store.admin()
        good = self.terms()
        changes = [dict(pool_minor=-1), dict(pool_minor=True), dict(pool_minor='200000'),
                   dict(currency='EUR'), dict(end_time=good['start_time']),
                   dict(rewards_minor={'1': 200000}),
                   dict(rewards_minor={str(rank): 1 for rank in range(1, 11)}),
                   dict(pool_minor=None, rewards_minor={str(rank): 0 for rank in range(1, 11)})]
        before = self.config.state_path.read_bytes()
        recovery_files = set(self.config.state_path.parent.joinpath('recovery').glob('*.json'))
        for change in changes:
            with self.subTest(change=change):
                candidate = {**admin, 'empiredrop_prizes': {**good, **change}}
                with self.assertRaises(ValueError):
                    self.store.save(candidate, revision, backup_reason='must-not-be-created')
                self.assertEqual(self.config.state_path.read_bytes(), before)
                self.assertEqual(set(self.config.state_path.parent.joinpath('recovery').glob('*.json')), recovery_files)

    def test_malformed_active_settings_on_startup_preserve_original_file(self):
        with self.store.connection(transaction=True) as doc:
            doc['admin']['empiredrop_prizes'] = {**self.terms(), 'pool_minor': -1}
        before = self.config.state_path.read_bytes()
        with self.assertRaises(ValueError):
            Store(self.config)
        self.assertEqual(self.config.state_path.read_bytes(), before)

    def test_snapshot_prize_scope_and_candidate_terms_must_match_before_commit(self):
        revision, admin = self.store.admin()
        admin['empiredrop_prizes'] = self.terms()
        correct = self.snapshot(admin)
        before = self.config.state_path.read_bytes()
        bad = [self.terms(slug='other-race'),
               self.terms(start=VERIFIED_CURRENT_RACE['start_time'] + 3600),
               self.terms(pool=150000)]
        for record in bad:
            with self.subTest(record=record):
                with self.assertRaises(ValueError):
                    self.store.save(admin, revision, empire_snapshot={**correct, 'prize_announcement': record})
                self.assertEqual(self.config.state_path.read_bytes(), before)
        with self.assertRaises(ValueError):
            self.store.publish('empiredrop', {**correct, 'prize_announcement': bad[0]}, expected_revision=revision)
        self.assertEqual(self.config.state_path.read_bytes(), before)

    def test_stale_publication_cannot_restore_an_older_prize_announcement(self):
        revision, admin = self.store.admin()
        older = {**admin, 'empiredrop_prizes': self.terms(pool=200000)}
        newer = {**admin, 'empiredrop_prizes': self.terms(pool=300000)}
        self.store.save(newer, revision, empire_snapshot=self.snapshot(newer))
        before = self.config.state_path.read_bytes()
        with self.assertRaises(Conflict):
            self.store.save(older, revision, empire_snapshot=self.snapshot(older))
        self.assertEqual(self.config.state_path.read_bytes(), before)
        self.assertEqual(self.store.live('empiredrop')['prize_announcement']['pool_minor'], 300000)

    def test_archiving_old_live_cache_records_previous_matching_admin_terms(self):
        revision, admin = self.store.admin()
        old_terms = self.terms(pool=250000, rewards={str(rank): 25000 for rank in range(1, 11)})
        admin['empiredrop_prizes'] = old_terms
        revision = self.store.save(admin, revision)
        old = self.snapshot(admin, include_prizes=False)
        self.store.publish('empiredrop', old, expected_revision=revision)
        admin['empiredrop_api']['race_slug'] = 'next-race'
        admin['empiredrop_prizes'] = self.terms(slug='next-race', pool=500000)
        self.store.save(admin, revision, empire_snapshot=self.snapshot(admin))
        record = self.store.empire_history(raw=True)[0]
        self.assertEqual(record['snapshot']['prize_announcement'], old_terms)
        self.assertEqual(self.store.empire_history()[0]['prize_pool'], prize_public(old_terms))
        self.assertEqual(Store(self.config).empire_history(raw=True)[0], record)

    def test_existing_historical_announcement_is_not_relabelled_by_current_settings(self):
        _, admin = self.store.admin()
        old = self.snapshot(admin)
        old_terms = copy.deepcopy(old['prize_announcement'])
        changed_admin = {**admin, 'empiredrop_prizes': self.terms(pool=900000)}
        with self.store.connection(transaction=True) as doc:
            self.store.archive_empire_in(doc, old, changed_admin)
            doc['admin'] = changed_admin
        restored = self.restored_store(self.export())
        self.assertEqual(restored.empire_history(raw=True)[0]['snapshot']['prize_announcement'], old_terms)
        self.assertEqual(restored.admin()[1]['empiredrop_prizes']['pool_minor'], 900000)

    def test_legacy_history_without_prize_is_not_backfilled_during_recovery(self):
        _, admin = self.store.admin()
        old = self.snapshot(admin, include_prizes=False)
        record = self.store.empire_archive_record(old, None, archived_at=self.now - 30)
        exported = self.export()
        exported['empiredrop_prizes'] = self.terms(pool=900000)
        exported['empiredrop_history'] = [record]
        restored = self.restored_store(exported)
        preserved = restored.empire_history(raw=True)[0]['snapshot']
        self.assertNotIn('prize_announcement', preserved)
        self.assertFalse(restored.empire_history()[0]['prize_pool']['announced'])

    def test_invalid_recovered_prize_preserves_valid_rows_and_raw_metadata_inert(self):
        _, admin = self.store.admin()
        value = self.snapshot(admin)
        malformed = self.terms(slug='wrong-race')
        value['prize_announcement'] = malformed
        exported = self.export()
        exported['empiredrop_saved'] = value
        exported['empiredrop_history'] = [dict(snapshot=copy.deepcopy(value), archived_at=self.now - 1,
                                               reason='synthetic-invalid-prize')]
        restored = self.restored_store(exported)
        self.assertEqual(restored.live('empiredrop')['rows'], value['rows'])
        self.assertEqual(restored.live('empiredrop')['prize_announcement'], {})
        self.assertEqual(restored.empire_history()[0]['rows'][0]['wager'], '$12.00')
        self.assertFalse(restored.empire_history()[0]['prize_pool']['announced'])
        detached = restored.admin()[1]['detached_empiredrop_prizes']
        self.assertTrue(any(item['prize_announcement'] == malformed for item in detached))
        before = restored.path.read_bytes()
        Store(restored.config)
        self.assertEqual(restored.path.read_bytes(), before)

    def test_full_recovery_keeps_active_and_archived_pools_rewards_and_source_binding(self):
        revision, admin = self.store.admin()
        old_terms = self.terms(rewards={str(rank): 20000 for rank in range(1, 11)})
        admin['empiredrop_prizes'] = old_terms
        revision = self.store.save(admin, revision, empire_snapshot=self.snapshot(admin))
        admin['empiredrop_api']['race_slug'] = 'second-race'
        admin['empiredrop_prizes'] = self.terms(slug='second-race', pool=300000,
                                              rewards={str(rank): 30000 for rank in range(1, 11)})
        self.now += 1
        self.store.save(admin, revision, empire_snapshot=self.snapshot(admin))
        recovered = self.restored_store(self.export())
        self.assertEqual(recovered.admin()[1]['empiredrop_prizes'], admin['empiredrop_prizes'])
        self.assertEqual(recovered.live('empiredrop'), self.store.live('empiredrop'))
        self.assertEqual(recovered.empire_history(raw=True), self.store.empire_history(raw=True))
        self.assertEqual(recovered.empire_history(raw=True)[0]['snapshot']['prize_announcement'], old_terms)
        _, changed = recovered.admin()
        changed['empiredrop_race']['end_time'] += 3600
        self.assertEqual(prize_announcement(changed), {})

    def test_recovery_fingerprint_changes_for_prize_only_or_reward_only_edit(self):
        _, admin = self.store.admin()
        initial = {**admin, 'empiredrop_prizes': self.terms()}
        changed_pool = {**admin, 'empiredrop_prizes': self.terms(pool=300000)}
        changed_rewards = {**admin, 'empiredrop_prizes': self.terms(
            rewards={str(rank): 20000 for rank in range(1, 11)})}
        self.assertNotEqual(admin_fingerprint(initial), admin_fingerprint(changed_pool))
        self.assertNotEqual(admin_fingerprint(initial), admin_fingerprint(changed_rewards))


if __name__ == '__main__':
    unittest.main()
