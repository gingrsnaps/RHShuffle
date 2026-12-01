"""Durable EmpireDrop selection, migration, history and atomic publication.

Only synthetic account/provider fixtures and temporary JSON files are used.
Provider failures and responses are controlled; no network request is made.
"""
import copy
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from config import Config
from empiredrop import (CURRENT_RACE_SLUG, DEFAULT_RACE, VERIFIED_CURRENT_RACE,
                        EmpireDropBoard, schedule, scope_id)
from integrations import ProviderError
from race_support import EASTERN
from runtime import Runtime
from storage import Conflict, EMPIRE_HISTORY_LIMIT, Store
from store_schema import EMPIRE_CURRENT_MIGRATION, upgrade_store


def at(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=EASTERN).timestamp())


NOW = at('2026-12-01T12:00')
OLD_FIXED = {'mode': 'custom', 'start_time': 1795906800, 'end_time': 1798498800}
FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'legacy_seed.json'


class EmpirePersistenceFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {'APP_ENV': 'test',
                              'ADMIN_BOOTSTRAP_PASS': 'synthetic-test-only'}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.now = NOW
        self.clock = patch('time.time', side_effect=lambda: self.now)
        self.clock.start(); self.addCleanup(self.clock.stop)
        self.config = Config(Path(self.temp.name))
        self.seed = json.loads(FIXTURE.read_text(encoding='utf-8'))
        self.config.seed.parent.mkdir(parents=True, exist_ok=True)
        self.config.seed.write_text(json.dumps(self.seed), encoding='utf-8')

    def store(self):
        value = Store(self.config)
        self.addCleanup(value.close)
        return value

    def snapshot(self, admin, slug='synthetic-race', *, amount='$43.21'):
        period = schedule(admin)
        return dict(scope=scope_id(period), race_slug=slug, source_signature='3'*64,
                    start_time=period['start_time'], end_time=period['end_time'],
                    updated_at=self.now - 1, attempt_at=self.now - 1,
                    rows=[dict(rank=1, source_rank=2, username='SyntheticPlayer',
                               wager=amount, provider_id='synthetic-id', native_minor=4321)],
                    provider_name='Synthetic verified race', source_mode='selected_race',
                    currency='USD', source_currency='USD', fx_rate='1', fx_note='Native USD amounts',
                    provider_start_et=period['start_et'], provider_end_et=period['end_et'],
                    provider_active=True, cache_duration=300, error='', error_kind='')


class VerifiedRaceMigrationTests(EmpirePersistenceFixture):
    def test_only_untouched_obsolete_defaults_adopt_verified_race(self):
        for previous in (None, {}, DEFAULT_RACE, {'day': 28, 'hour': 18}, {'mode': 'weekly'}, OLD_FIXED):
            with self.subTest(previous=previous):
                candidate = copy.deepcopy(self.seed)
                if previous is None:
                    candidate.pop('empiredrop_race', None)
                else:
                    candidate['empiredrop_race'] = copy.deepcopy(previous)
                original_site = copy.deepcopy(candidate['site_settings'])
                changed, _ = upgrade_store(candidate, self.config.site, {},
                                           empire_defaults=self.config.empiredrop)
                self.assertEqual(changed['empiredrop_race'], VERIFIED_CURRENT_RACE)
                self.assertEqual(changed['empiredrop_api']['race_slug'], CURRENT_RACE_SLUG)
                for key, value in original_site.items():
                    self.assertEqual(changed['site_settings'][key], value)
                self.assertEqual(changed['secret_key'], self.seed['secret_key'])
                self.assertEqual(set(changed['users']), set(self.seed['users']))
                proof = changed['migration_evidence'][EMPIRE_CURRENT_MIGRATION]
                self.assertTrue(proof['applied'])
                self.assertEqual(proof['previous_race'], previous)

    def test_explicit_source_environment_custom_anchor_and_audit_are_preserved(self):
        cases = [
            ({'empiredrop_api': {'race_slug': 'deliberately-selected'}}, None),
            ({}, {**self.config.empiredrop, 'race_slug': 'environment-selected'}),
            ({'empiredrop_race': {'mode': 'custom', 'start_time': 1796065200, 'end_time': 1798653600}}, None),
            ({'empiredrop_race': {'mode': 'monthly', 'day': 15, 'hour': 19}}, None),
            ({'empiredrop_race': OLD_FIXED, 'audit_log': [{'action': 'empiredrop_schedule'}]}, None),
            ({'audit_log': [{'action': 'empiredrop_source'}]}, None),
        ]
        for changes, defaults in cases:
            with self.subTest(changes=changes, environment=bool(defaults)):
                candidate = {**copy.deepcopy(self.seed), **copy.deepcopy(changes)}
                upgraded, _ = upgrade_store(candidate, self.config.site, {},
                    empire_defaults=defaults or self.config.empiredrop)
                self.assertEqual(upgraded['empiredrop_race'], candidate['empiredrop_race'])
                self.assertEqual(upgraded.get('empiredrop_api'), candidate.get('empiredrop_api'))
                self.assertFalse(upgraded['migration_evidence'][EMPIRE_CURRENT_MIGRATION]['applied'])
                self.assertTrue(upgraded['migrations'][EMPIRE_CURRENT_MIGRATION])

    def test_migration_keeps_existing_cache_and_archives_once_with_complete_backup(self):
        store = self.store()
        with store.connection(transaction=True) as doc:
            doc['admin']['empiredrop_race'] = copy.deepcopy(DEFAULT_RACE)
            doc['admin']['empiredrop_api'] = {'race_slug': ''}
            doc['admin']['migrations'].pop(EMPIRE_CURRENT_MIGRATION)
            doc['admin'].get('migration_evidence', {}).pop(EMPIRE_CURRENT_MIGRATION, None)
            original = self.snapshot(doc['admin'], 'old-provider-race')
            doc['live']['empiredrop'] = copy.deepcopy(original)
            shuffle = copy.deepcopy(doc['live']['shuffle'])
            revision = doc['revision']
            backups = len(doc['recoveries'])
        reopened = self.store()
        with reopened.connection() as doc:
            self.assertEqual(doc['admin']['empiredrop_race'], VERIFIED_CURRENT_RACE)
            self.assertEqual(doc['revision'], revision + 1)
            self.assertEqual(doc['live']['empiredrop'], original)
            self.assertEqual(doc['live']['shuffle'], shuffle)
            self.assertEqual(len(doc['recoveries']), backups + 1)
            backup = self.config.state_path.parent / 'recovery' / doc['recoveries'][-1]['file']
            previous = json.loads(backup.read_text())['document']
            self.assertEqual(previous['admin']['empiredrop_race'], DEFAULT_RACE)
            self.assertEqual(previous['live']['empiredrop'], original)
        self.assertEqual(reopened.empire_history(raw=True)[0]['snapshot'], original)
        first = self.config.state_path.read_bytes()
        self.store()
        self.assertEqual(self.config.state_path.read_bytes(), first)

    def test_first_import_preserves_old_scope_in_history_and_future_reset_survives(self):
        old = self.snapshot(self.seed, 'old-provider-race')
        self.seed['empiredrop_saved'] = old
        self.config.seed.write_text(json.dumps(self.seed), encoding='utf-8')
        store = self.store()
        self.assertEqual(len(store.empire_history()), 1)
        self.assertEqual(store.empire_history(raw=True)[0]['snapshot'], old)
        revision, admin = store.admin()
        admin['empiredrop_race'] = copy.deepcopy(DEFAULT_RACE)
        admin['empiredrop_api'] = {'race_slug': ''}
        store.save(admin, revision)
        restarted = self.store()
        self.assertEqual(restarted.admin()[1]['empiredrop_race'], DEFAULT_RACE)
        self.assertEqual(restarted.admin()[1]['empiredrop_api']['race_slug'], '')
        self.assertEqual(len(restarted.empire_history()), 1)


class EmpireHistoryTests(EmpirePersistenceFixture):
    def test_schedule_edit_archives_before_failed_replacement_and_survives_restart(self):
        store = self.store()
        revision, admin = store.admin()
        old = self.snapshot(admin, CURRENT_RACE_SLUG)
        store.publish('empiredrop', old, expected_revision=revision)
        admin['empiredrop_race'] = {'mode': 'custom', 'start_time': 1798675200, 'end_time': 1801353600}
        admin['empiredrop_api'] = {'race_slug': 'next-race'}
        next_revision = store.save(admin, revision)
        self.assertEqual(store.empire_history()[0]['rows'][0]['wager'], '$43.21')
        pending = dict(scope=scope_id(schedule(admin)), rows=[], updated_at=0,
                       attempt_at=self.now, error='Provider not ready', error_kind='no_race')
        store.publish('empiredrop', pending, expected_revision=next_revision)
        restarted = self.store()
        self.assertEqual(restarted.live('empiredrop'), pending)
        self.assertEqual(len(restarted.empire_history()), 1)
        archived = restarted.empire_history(raw=True)[0]['snapshot']
        self.assertEqual({key: value for key, value in archived.items() if key != 'prize_announcement'}, old)
        self.assertEqual(archived['prize_announcement']['pool_minor'], 200000)

    def test_same_race_refresh_failure_and_key_signature_change_do_not_duplicate_history(self):
        store = self.store()
        revision, admin = store.admin()
        value = self.snapshot(admin, CURRENT_RACE_SLUG)
        store.publish('empiredrop', value, expected_revision=revision)
        failed = {**value, 'attempt_at': self.now, 'error': 'Synthetic failure', 'error_kind': 'connection'}
        store.publish('empiredrop', failed, expected_revision=revision)
        self.assertEqual(store.empire_history(), [])
        refreshed = {**value, 'source_signature': '4'*64, 'updated_at': self.now}
        store.publish('empiredrop', refreshed, expected_revision=revision)
        self.assertEqual(store.empire_history(), [])
        self.assertEqual(store.admin()[0], revision)

    def month_rollover(self, failure):
        store = self.store()
        revision, admin = store.admin()
        admin['empiredrop_race'] = copy.deepcopy(DEFAULT_RACE)
        admin['empiredrop_api'] = {'race_slug': ''}
        revision = store.save(admin, revision)
        old = self.snapshot(admin, 'old-month-race')
        old['source_mode'] = 'automatic_discovery'
        store.publish('empiredrop', old, expected_revision=revision)
        shuffle = store.live('shuffle')
        self.now = at('2026-12-28T18:00')
        board = EmpireDropBoard(self.config, store)
        new = self.snapshot(admin, 'new-month-race')
        metadata = {key: value for key, value in new.items()
                    if key not in ('rows', 'scope', 'source_signature', 'updated_at', 'attempt_at')}
        reply = patch.object(board, 'fetch_details', side_effect=ProviderError('No next race yet', kind='no_race')) \
            if failure else patch.object(board, 'fetch_details', return_value=(new['rows'], metadata))
        with reply:
            result = board.check()
        self.assertEqual(result['scope'], scope_id(schedule(admin)))
        self.assertNotEqual(result['scope'], old['scope'])
        self.assertEqual(result['updated_at'] == 0, failure)
        self.assertEqual(store.admin()[0], revision)
        self.assertEqual(store.live('shuffle'), shuffle)
        restarted = self.store()
        self.assertEqual(restarted.empire_history(raw=True)[0]['snapshot'], old)
        self.assertEqual(len(restarted.empire_history()), 1)
        self.assertEqual(restarted.live('empiredrop'), result)

    def test_natural_month_rollover_preserves_old_data_when_next_race_missing(self):
        self.month_rollover(True)

    def test_natural_month_rollover_preserves_old_data_when_next_race_succeeds(self):
        self.month_rollover(False)

    def test_restart_after_monthly_cutoff_archives_before_any_provider_request(self):
        store = self.store()
        revision, admin = store.admin()
        admin['empiredrop_race'] = copy.deepcopy(DEFAULT_RACE)
        admin['empiredrop_api'] = {'race_slug': ''}
        revision = store.save(admin, revision)
        old = self.snapshot(admin, 'old-month-race')
        store.publish('empiredrop', old, expected_revision=revision)
        self.now = at('2026-12-28T18:00')
        with patch('empiredrop.requests.get') as request:
            restarted = self.store()
        request.assert_not_called()
        self.assertEqual(restarted.live('empiredrop'), old)
        self.assertEqual(restarted.empire_history(raw=True)[0]['snapshot'], old)
        self.assertEqual(restarted.admin()[1]['empiredrop_race'], DEFAULT_RACE)
        self.assertEqual(restarted.admin()[0], revision)
        before = self.config.state_path.read_bytes()
        self.store()
        self.assertEqual(self.config.state_path.read_bytes(), before)

    def test_history_is_bounded_by_distinct_race_and_keeps_latest_confirmed_copy(self):
        store = self.store()
        _, admin = store.admin()
        for number in range(EMPIRE_HISTORY_LIMIT + 3):
            self.now += 1
            value = self.snapshot(admin, 'synthetic-race-' + str(number))
            with store.connection(transaction=True) as doc:
                store.archive_empire_in(doc, value, admin)
        records = store.empire_history(raw=True)
        self.assertEqual(len(records), EMPIRE_HISTORY_LIMIT)
        self.assertEqual(records[0]['race_slug'], 'synthetic-race-3')
        self.now += 1
        replacement = self.snapshot(admin, records[-1]['race_slug'], amount='$50.00')
        with store.connection(transaction=True) as doc:
            store.archive_empire_in(doc, replacement, admin)
            store.archive_empire_in(doc, replacement, admin)
        self.assertEqual(len(store.empire_history()), EMPIRE_HISTORY_LIMIT)
        self.assertEqual(store.empire_history()[0]['rows'][0]['wager'], '$50.00')
        self.assertEqual(len(self.store().empire_history()), EMPIRE_HISTORY_LIMIT)

    def test_private_summary_exposes_only_needed_history_fields(self):
        store = self.store()
        _, admin = store.admin()
        value = self.snapshot(admin, CURRENT_RACE_SLUG)
        value['unexpected_private_metadata'] = 'synthetic-internal-value'
        with store.connection(transaction=True) as doc:
            store.archive_empire_in(doc, value, admin)
        summary = store.empire_history()[0]
        self.assertEqual(summary['status'], 'last_confirmed')
        self.assertEqual(summary['provider_start_et'], schedule(admin)['start_et'])
        self.assertEqual(set(summary['rows'][0]), {'rank', 'source_rank', 'username', 'provider_id', 'wager'})
        self.assertEqual(summary['rows'][0]['provider_id'], 'synthetic-id')
        self.assertNotIn('source_signature', json.dumps(summary))
        self.assertNotIn('unexpected_private_metadata', json.dumps(summary))
        self.assertIn('unexpected_private_metadata', store.empire_history(raw=True)[0]['snapshot'])
        runtime = Runtime(self.config)
        self.assertNotIn('history', runtime.public()['empiredrop'])


class AtomicEmpirePublicationTests(EmpirePersistenceFixture):
    def prepared(self):
        store = self.store()
        revision, admin = store.admin()
        old = self.snapshot(admin, CURRENT_RACE_SLUG)
        store.publish('empiredrop', old, expected_revision=revision)
        admin['empiredrop_race'] = {**admin['empiredrop_race'],
            'start_time': admin['empiredrop_race']['start_time'] + 3600,
            'end_time': admin['empiredrop_race']['end_time'] + 3600}
        admin['empiredrop_api'] = {'race_slug': 'new-selected-race'}
        return store, revision, admin, old, self.snapshot(admin, 'new-selected-race')

    def test_runtime_commit_publishes_dates_source_and_snapshot_together(self):
        store, revision, candidate, old, new = self.prepared()
        shuffle = store.live('shuffle')
        runtime = Runtime(self.config)
        runtime.commit(candidate, revision, empire_snapshot=new, reason='synthetic-verified-publication')
        current_revision, saved_admin, saved = store.read_service('empiredrop')
        self.assertEqual(current_revision, revision + 1)
        self.assertEqual(saved_admin['empiredrop_race'], candidate['empiredrop_race'])
        self.assertEqual(saved_admin['empiredrop_api']['race_slug'], new['race_slug'])
        self.assertEqual(saved, new)
        self.assertEqual(runtime.empiredrop.saved, new)
        self.assertEqual(store.live('shuffle'), shuffle)
        self.assertEqual(len(store.empire_history()), 1)
        archived = store.empire_history(raw=True)[0]['snapshot']
        self.assertEqual({key: value for key, value in archived.items() if key != 'prize_announcement'}, old)
        self.assertEqual(archived['prize_announcement']['pool_minor'], 200000)
        self.assertEqual(self.store().read_service('empiredrop'), store.read_service('empiredrop'))

    def test_stale_admin_commit_and_stale_provider_publish_have_no_side_effects(self):
        store, revision, candidate, old, new = self.prepared()
        other = self.store()
        _, edited = other.admin()
        edited['site_settings']['race_description'] = 'Concurrent synthetic admin change'
        other.save(edited, revision)
        before = self.config.state_path.read_bytes()
        with self.assertRaises(Conflict):
            store.save(candidate, revision, empire_snapshot=new, backup_reason='must-not-write')
        self.assertEqual(self.config.state_path.read_bytes(), before)
        with self.assertRaises(Conflict):
            store.publish('empiredrop', new, expected_revision=revision)
        self.assertEqual(self.config.state_path.read_bytes(), before)
        self.assertEqual(store.empire_history(), [])
        self.assertEqual(store.live('empiredrop'), old)

    def test_twenty_row_provider_race_publishes_archives_and_recovers_without_truncation(self):
        store, revision, candidate, _, first = self.prepared()
        first['provider_rows_limit'] = 20
        first['rows'] = [dict(rank=rank, source_rank=rank, username='SyntheticPlayer'+str(rank),
                              wager='$1.00', provider_id='synthetic-'+str(rank), native_minor=100)
                         for rank in range(1, 21)]
        revision = store.save(candidate, revision, empire_snapshot=first)
        self.assertEqual(store.live('empiredrop')['rows'], first['rows'])
        self.now += 1
        candidate['empiredrop_api'] = {'race_slug': 'second-twenty-row-race'}
        second = {**copy.deepcopy(first), 'race_slug': 'second-twenty-row-race',
                  'updated_at': self.now, 'attempt_at': self.now}
        store.save(candidate, revision, empire_snapshot=second)
        self.assertEqual(len(store.empire_history()[0]['rows']), 20)
        with store.connection() as doc:
            exported = copy.deepcopy(doc['admin'])
            exported['empiredrop_saved'] = copy.deepcopy(doc['live']['empiredrop'])
            exported['empiredrop_history'] = copy.deepcopy(doc['empiredrop_history'])
        config = Config(Path(self.temp.name) / 'twenty-row-recovery')
        config.recovery.parent.mkdir(parents=True, exist_ok=True)
        config.recovery.write_text(json.dumps(exported), encoding='utf-8')
        recovered = Store(config)
        self.addCleanup(recovered.close)
        self.assertEqual(recovered.live('empiredrop'), second)
        self.assertEqual(recovered.empire_history(raw=True), store.empire_history(raw=True))
        self.assertEqual(len(recovered.empire_history()[0]['rows']), 20)
        self.assertEqual(Store(config).live('empiredrop'), second)

    def test_invalid_or_mismatched_atomic_snapshot_leaves_all_saved_state_untouched(self):
        store, revision, candidate, old, new = self.prepared()
        before = self.config.state_path.read_bytes()
        cases = [dict(scope=old['scope']), dict(race_slug='different-race'), dict(currency='EUR'),
                 dict(rows=[{**new['rows'][0], 'wager': '€43.21'}]),
                 dict(rows=[new['rows'][0], new['rows'][0]]), dict(rows={}), dict(updated_at=0)]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(ValueError):
                store.save(candidate, revision, empire_snapshot={**new, **change}, backup_reason='must-not-write')
            self.assertEqual(self.config.state_path.read_bytes(), before)


class EmpireRecoveryTests(EmpirePersistenceFixture):
    def test_recovery_round_trip_preserves_current_selection_history_and_retired_data(self):
        store = self.store()
        revision, admin = store.admin()
        old = self.snapshot(admin, 'previous-race')
        with store.connection(transaction=True) as doc:
            store.archive_empire_in(doc, old, admin)
        current = self.snapshot(admin, CURRENT_RACE_SLUG, amount='$99.00')
        store.publish('empiredrop', current, expected_revision=revision)
        with store.connection() as doc:
            exported = copy.deepcopy(doc['admin'])
            exported['empiredrop_saved'] = copy.deepcopy(doc['live']['empiredrop'])
            exported['empiredrop_history'] = copy.deepcopy(doc['empiredrop_history'])
            exported['retired_gameplay'] = {'community_boss': {'disabled_fixture': True}}
        destination = Path(self.temp.name) / 'restored'
        config = Config(destination)
        config.recovery.parent.mkdir(parents=True, exist_ok=True)
        config.recovery.write_text(json.dumps(exported), encoding='utf-8')
        recovered = Store(config)
        self.addCleanup(recovered.close)
        self.assertEqual(recovered.admin()[1]['empiredrop_race'], admin['empiredrop_race'])
        self.assertEqual(recovered.admin()[1]['empiredrop_api'], admin['empiredrop_api'])
        self.assertEqual(recovered.live('empiredrop'), current)
        self.assertEqual(recovered.empire_history(raw=True), store.empire_history(raw=True))
        with recovered.connection() as doc:
            self.assertEqual(doc['retired_gameplay'], exported['retired_gameplay'])
            self.assertNotIn('empiredrop_history', doc['admin'])
        self.assertEqual(Store(config).empire_history(raw=True), recovered.empire_history(raw=True))

    def test_existing_newer_history_wins_over_embedded_recovery_copy(self):
        store = self.store()
        _, admin = store.admin()
        old = self.snapshot(admin, 'same-historical-race')
        old_record = store.empire_archive_record(old, admin, archived_at=self.now - 20)
        self.now += 60
        new = self.snapshot(admin, 'same-historical-race', amount='$60.00')
        with store.connection(transaction=True) as doc:
            store.archive_empire_in(doc, new, admin)
            doc['admin']['empiredrop_history'] = [old_record]
        reopened = self.store()
        self.assertEqual(len(reopened.empire_history()), 1)
        self.assertEqual(reopened.empire_history()[0]['rows'][0]['wager'], '$60.00')
        self.assertNotIn('empiredrop_history', reopened.admin()[1])

    def test_invalid_archive_material_is_preserved_inert(self):
        store = self.store()
        invalid = {'scope': 'not-a-scope', 'snapshot': {'rows': 'invalid'}}
        with store.connection(transaction=True) as doc:
            doc['admin']['empiredrop_history'] = [invalid]
        reopened = self.store()
        self.assertEqual(reopened.empire_history(), [])
        self.assertEqual(reopened.admin()[1]['detached_empiredrop_history'], [invalid])
        before = self.config.state_path.read_bytes()
        self.store()
        self.assertEqual(self.config.state_path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
