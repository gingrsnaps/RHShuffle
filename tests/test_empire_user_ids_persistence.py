"""EmpireDrop provider IDs remain exact across saves, archives and recovery.

Uses synthetic identifiers, accounts and temporary JSON state. No network,
production credentials or production saved files are accessed.
"""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from config import Config
from empiredrop import EmpireDropBoard, schedule, scope_id
from integrations import ProviderError
from storage import Store


NOW = 1796144400
FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'legacy_seed.json'
CURRENT_IDS = ('0000012345', 'AbC_def-00042')
NEXT_IDS = ('next-0000012345', 'next-AbC_def-00042')


class EmpireUserIDPersistenceTests(unittest.TestCase):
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

    def snapshot(self, admin=None, ids=CURRENT_IDS):
        admin = admin or self.store.admin()[1]
        period = schedule(admin)
        board = EmpireDropBoard(self.config, self.store)
        value = dict(scope=scope_id(period), race_slug=admin['empiredrop_api']['race_slug'],
                     source_signature=board._signature(board._settings(admin)),
                     start_time=period['start_time'], end_time=period['end_time'],
                     updated_at=self.now - 1, attempt_at=self.now - 1,
                     currency='USD', source_currency='USD', provider_rows_limit=10,
                     provider_active=True, cache_duration=300, error='', error_kind='', rows=[])
        for rank, identifier in enumerate(ids, 1):
            # Provider-masked display names can collide; IDs remain distinct.
            row = dict(rank=rank, source_rank=rank, username='Pl******', wager='$12.00',
                       native_minor=1200, internal_fixture_note='not-an-admin-display-field')
            if identifier is not None:
                row['provider_id'] = identifier
            value['rows'].append(row)
        return value

    def publish_current(self, ids=CURRENT_IDS):
        revision, admin = self.store.admin()
        value = self.snapshot(admin, ids)
        self.store.save(admin, revision, empire_snapshot=value)
        return value

    def replace_race(self):
        revision, admin = self.store.admin()
        admin['empiredrop_api']['race_slug'] = 'next-synthetic-race'
        admin['empiredrop_race']['start_time'] += 3600
        admin['empiredrop_race']['end_time'] += 3600
        self.now += 1
        value = self.snapshot(admin, NEXT_IDS)
        self.store.save(admin, revision, empire_snapshot=value)
        return value

    def export(self):
        with self.store.connection() as doc:
            value = copy.deepcopy(doc['admin'])
            value['empiredrop_saved'] = copy.deepcopy(doc['live'].get('empiredrop'))
            value['empiredrop_history'] = copy.deepcopy(doc['empiredrop_history'])
        return value

    def recover(self, exported):
        config = Config(Path(self.temp.name) / 'recovered')
        config.recovery.parent.mkdir(parents=True, exist_ok=True)
        config.recovery.write_text(json.dumps(exported), encoding='utf-8')
        recovered = Store(config)
        self.addCleanup(recovered.close)
        return recovered

    @staticmethod
    def ids(rows):
        return tuple(row.get('provider_id') for row in rows)

    def test_current_raw_and_protected_ids_survive_restart_exactly(self):
        current = self.publish_current()
        self.assertEqual(self.ids(self.store.live('empiredrop')['rows']), CURRENT_IDS)
        self.assertEqual(len({row['username'] for row in current['rows']}), 1)
        restarted = Store(self.config)
        self.assertEqual(restarted.live('empiredrop')['rows'], current['rows'])
        protected = EmpireDropBoard(self.config, restarted).private_status()
        self.assertEqual(self.ids(protected['rows']), CURRENT_IDS)
        self.assertEqual(protected['rows'][0]['provider_id'], '0000012345')
        self.assertEqual(protected['rows'][1]['provider_id'], 'AbC_def-00042')

    def test_source_replacement_archives_old_ids_without_mixing_current_ids(self):
        previous = self.publish_current()
        current = self.replace_race()
        restarted = Store(self.config)
        self.assertEqual(self.ids(restarted.live('empiredrop')['rows']), NEXT_IDS)
        raw = restarted.empire_history(raw=True)
        private = restarted.empire_history()
        self.assertEqual(len(raw), 1)
        self.assertEqual(raw[0]['snapshot']['rows'], previous['rows'])
        self.assertEqual(self.ids(private[0]['rows']), CURRENT_IDS)
        self.assertNotEqual(raw[0]['scope'], current['scope'])
        self.assertNotEqual(raw[0]['race_slug'], current['race_slug'])

    def test_full_recovery_preserves_current_and_historical_ids_through_second_restart(self):
        self.publish_current()
        self.replace_race()
        exported = self.export()
        recovered = self.recover(exported)
        restarted = Store(recovered.config)
        self.assertEqual(restarted.live('empiredrop'), exported['empiredrop_saved'])
        self.assertEqual(restarted.empire_history(raw=True), exported['empiredrop_history'])
        self.assertEqual(self.ids(restarted.live('empiredrop')['rows']), NEXT_IDS)
        self.assertEqual(self.ids(restarted.empire_history()[0]['rows']), CURRENT_IDS)
        status = EmpireDropBoard(recovered.config, restarted).private_status()
        self.assertEqual(self.ids(status['rows']), NEXT_IDS)
        self.assertEqual(self.ids(status['history'][0]['rows']), CURRENT_IDS)

    def test_missing_legacy_ids_remain_valid_without_invented_identifiers(self):
        legacy = self.publish_current(ids=(None, None))
        recovered = self.recover(self.export())
        self.assertTrue(Store.valid_empire_snapshot(legacy, confirmed=True))
        self.assertEqual(recovered.live('empiredrop')['rows'], legacy['rows'])
        self.assertTrue(all('provider_id' not in row for row in recovered.live('empiredrop')['rows']))
        protected = EmpireDropBoard(recovered.config, recovered).private_status()
        self.assertEqual(self.ids(protected['rows']), ('', ''))
        revision, admin = recovered.admin()
        admin['empiredrop_api']['race_slug'] = 'after-legacy-race'
        recovered.save(admin, revision)
        restarted = Store(recovered.config)
        self.assertEqual(self.ids(restarted.empire_history()[0]['rows']), ('', ''))
        self.assertTrue(all('provider_id' not in row for row in restarted.empire_history(raw=True)[0]['snapshot']['rows']))

    def test_stale_idless_recovery_cache_never_replaces_current_ids(self):
        current = self.publish_current()
        stale = copy.deepcopy(current)
        stale['updated_at'] -= 60
        stale['attempt_at'] -= 60
        for row in stale['rows']:
            row.pop('provider_id')
        with self.store.connection(transaction=True) as doc:
            doc['admin']['empiredrop_saved'] = stale
        restarted = Store(self.config)
        self.assertEqual(restarted.live('empiredrop'), current)
        self.assertEqual(self.ids(restarted.live('empiredrop')['rows']), CURRENT_IDS)
        detached = restarted.admin()[1]['detached_snapshots']
        self.assertTrue(any(item.get('provider') == 'empiredrop' and item.get('snapshot') == stale
                            for item in detached))

    def test_failed_provider_refresh_retains_exact_ids_in_current_and_recovered_rows(self):
        current = self.publish_current()
        board = EmpireDropBoard(self.config, self.store)
        with patch.object(board, 'fetch_details', side_effect=ProviderError('Synthetic failure', kind='connection')):
            saved = board.check()
        self.assertEqual(saved['rows'], current['rows'])
        self.assertEqual(saved['updated_at'], current['updated_at'])
        self.assertEqual(saved['error_kind'], 'connection')
        recovered = self.recover(self.export())
        self.assertEqual(self.ids(recovered.live('empiredrop')['rows']), CURRENT_IDS)

    def test_public_projection_omits_provider_ids_and_history_while_protected_rows_include_them(self):
        self.publish_current()
        self.replace_race()
        board = EmpireDropBoard(self.config, self.store)
        private = board.private_status()
        public = board.public()
        self.assertEqual(self.ids(private['rows']), NEXT_IDS)
        self.assertEqual(self.ids(private['history'][0]['rows']), CURRENT_IDS)
        self.assertNotIn('history', public)
        self.assertTrue(all('provider_id' not in row for row in public['rows']))
        for identifier in CURRENT_IDS + NEXT_IDS:
            self.assertNotIn(identifier, json.dumps(public))
        self.assertTrue(all(row['id'] not in NEXT_IDS for row in public['rows']))
        self.assertTrue(all('internal_fixture_note' not in row and 'native_minor' not in row
                            for row in private['rows'] + private['history'][0]['rows']))

    def test_nonstring_id_is_rejected_without_overwriting_saved_rows(self):
        current = self.publish_current()
        revision, admin = self.store.admin()
        invalid = copy.deepcopy(current)
        invalid['rows'][0]['provider_id'] = 12345
        before = self.config.state_path.read_bytes()
        with self.assertRaises(ValueError):
            self.store.save(admin, revision, empire_snapshot=invalid)
        self.assertEqual(self.config.state_path.read_bytes(), before)
        self.assertEqual(self.store.live('empiredrop'), current)


if __name__ == '__main__':
    unittest.main()
