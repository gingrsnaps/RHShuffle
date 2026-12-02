"""Saved Shuffle periods are operator-controlled, including expired weeks.

Exercises the real review/confirm HTTP flow and durable temporary stores with
synthetic credentials and provider replies. No outbound requests or workers.
"""
import copy
from datetime import datetime
import html
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock, patch

from race import calculate, empty, normalize
from race_support import EASTERN, TEXT_LIMITS, URL_FIELDS, local_input, race_key


def at(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=EASTERN).timestamp())


SOURCE = [
    {'username': 'AlphaPlayer', 'weightedWagerAmount': '100.25',
     'wagerAmount': '200.50', 'campaignCode': 'Red'},
    {'username': 'BetaPlayer', 'weightedWagerAmount': '80.00',
     'wagerAmount': '400.00', 'campaignCode': 'Red'},
]


class ManualShuffleScheduleTests(unittest.TestCase):
    def setUp(self):
        from wager_backend import create_app

        self.now = at('2026-12-01T19:02')
        clock = patch('time.time', side_effect=lambda: self.now)
        clock.start(); self.addCleanup(clock.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        environment = patch.dict(os.environ, {
            'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'synthetic-manual-schedule-password',
        }, clear=True)
        environment.start(); self.addCleanup(environment.stop)
        self.app = create_app(Path(self.temp.name), testing=True)
        self.runtime = self.app.extensions['runtime']
        self.config = self.app.extensions['settings']
        self.addCleanup(self.runtime.store.close)
        self.runtime.providers = Mock()
        self.runtime.providers.shuffle.return_value = copy.deepcopy(SOURCE)
        self.runtime.providers.last_http_status.return_value = 200
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session.update(user='gingrsnaps', auth_version=1, csrf='test-csrf')

    def fields(self, start, end):
        site = self.runtime.admin['site_settings']
        values = {key: site.get(key, '') for key in (*TEXT_LIMITS, *URL_FIELDS, 'kick_channel_slug')}
        values.update(csrf='test-csrf', action='save_race', tab='race',
                      revision=str(self.runtime.revision), start_et=start, end_et=end)
        values.update({'prize_' + key: str(value) for key, value in site['prizes'].items()})
        return values

    def confirm(self, fields):
        before = copy.deepcopy(self.runtime.store.admin()[1])
        preview = self.client.post('/admin/action', data=fields)
        self.assertEqual(preview.status_code, 200, preview.text)
        token = re.search(r'name="review_token" value="([^"]+)"', preview.text)
        self.assertIsNotNone(token, preview.text)
        self.assertEqual(self.runtime.store.admin()[1], before, 'Review must not publish a draft.')
        published = self.client.post('/admin/action', data={
            **fields, 'confirm_race': 'yes', 'review_token': html.unescape(token.group(1)),
        })
        self.assertEqual(published.status_code, 303, published.text)
        return self.client.get(published.headers['Location'])

    def assert_window(self, value, start, end):
        site = value['site'] if 'site' in value else value['site_settings']
        self.assertEqual((site['start_time'], site['end_time']), (at(start), at(end)))

    def test_expired_tuesday_week_stays_exact_after_save_reads_and_restart(self):
        from runtime import Runtime

        # Reproduce selecting the prior week after the December 1 cutoff.
        candidate = copy.deepcopy(self.runtime.admin)
        candidate['site_settings'].update(start_time=at('2026-12-01T18:00'),
                                          end_time=at('2026-12-08T18:00'))
        self.runtime.commit(candidate, self.runtime.revision,
                            snapshot=empty(candidate['site_settings']))
        start, end = '2026-11-24T18:00', '2026-12-01T18:00'
        response = self.confirm(self.fields(start, end))
        self.assertEqual(response.status_code, 200)
        self.assertIn('value="' + start + '"', response.text)
        self.assertIn('value="' + end + '"', response.text)
        self.assertFalse(self.runtime.admin['shuffle_weekly'])
        revision, stored = self.runtime.store.admin()
        history = copy.deepcopy(stored['race_history'])
        for _ in range(3):
            self.assert_window(self.client.get('/public-state').json, start, end)
            self.assert_window(self.client.get('/admin/status?tab=shuffle').json, start, end)
            self.runtime.sync()
        self.assertEqual(self.runtime.revision, revision)
        self.assertEqual(self.runtime.admin['race_history'], history)
        restarted = Runtime(self.config)
        self.addCleanup(restarted.store.close)
        self.assert_window(restarted.public(), start, end)
        self.assertFalse(restarted.admin['shuffle_weekly'])
        self.assertEqual(restarted.admin['race_history'], history)

    def test_custom_hours_and_minutes_publish_and_archive_prior_results(self):
        self.runtime.check('shuffle')
        candidate = copy.deepcopy(self.runtime.admin)
        candidate['overrides'] = {'AlphaPlayer': '123.45'}
        snapshot = calculate(self.runtime.shuffle, candidate, self.config)
        self.runtime.commit(candidate, self.runtime.revision, snapshot=snapshot)
        prior_site = copy.deepcopy(candidate['site_settings'])
        prior_rows = copy.deepcopy(snapshot['rows'])
        prior_overrides = copy.deepcopy(candidate['overrides'])
        start, end = '2026-12-01T19:17', '2026-12-09T02:43'
        response = self.confirm(self.fields(start, end))
        self.assertEqual(response.status_code, 200)
        self.assert_window(self.runtime.store.admin()[1], start, end)
        archive = self.runtime.admin['race_history'][-1]
        self.assertEqual(archive['site_settings'], prior_site)
        self.assertEqual(archive['overrides'], prior_overrides)
        self.assertEqual(archive['leaderboard_snapshots']['last_top15'], prior_rows)
        self.assertEqual(self.runtime.admin['overrides'], {})
        self.assertEqual(self.runtime.admin['site_settings']['prizes'], prior_site['prizes'])
        self.assertFalse(self.runtime.admin['shuffle_weekly'])
        self.now = at('2027-01-01T12:00')
        self.assert_window(self.runtime.public(), start, end)

    def test_old_true_flag_migrates_without_losing_saved_state(self):
        from runtime import Runtime
        from store_schema import MANUAL_SHUFFLE_MIGRATION

        self.runtime.check('shuffle')
        candidate = copy.deepcopy(self.runtime.admin)
        candidate['overrides'] = {'AlphaPlayer': '432.10'}
        snapshot = calculate(self.runtime.shuffle, candidate, self.config)
        self.runtime.commit(candidate, self.runtime.revision, snapshot=snapshot)
        with self.runtime.store.connection(transaction=True) as document:
            document['admin']['shuffle_weekly'] = True
            document['admin']['migrations'].pop(MANUAL_SHUFFLE_MIGRATION, None)
            document['admin'].get('migration_evidence', {}).pop(MANUAL_SHUFFLE_MIGRATION, None)
            original = copy.deepcopy(document)
        restarted = Runtime(self.config)
        self.addCleanup(restarted.store.close)
        saved = restarted.store.admin()[1]
        for key in ('site_settings', 'overrides', 'users', 'secret_key', 'race_history'):
            self.assertEqual(saved[key], original['admin'][key], key)
        self.assertFalse(saved['shuffle_weekly'])
        self.assertTrue(saved['migrations'][MANUAL_SHUFFLE_MIGRATION])
        self.assertEqual(restarted.store.live('shuffle'), original['live']['shuffle'])
        revision = restarted.revision
        self.now = at('2027-02-15T12:00')
        for _ in range(3):
            restarted.sync()
        self.assertEqual(restarted.revision, revision)
        self.assertEqual(restarted.admin['overrides'], original['admin']['overrides'])
        self.assertEqual(restarted.shuffle['rows'], original['live']['shuffle']['rows'])
        self.assertTrue(list((self.config.root / 'data/recovery').glob('*.json')))

    def test_legacy_august_dates_and_corresponding_snapshots_survive_upgrade(self):
        from store_schema import upgrade_store, CALENDAR_MIGRATION, MANUAL_SHUFFLE_MIGRATION

        candidate = copy.deepcopy(self.runtime.admin)
        candidate['site_settings'].update(start_time=1785880800, end_time=1786485600)
        candidate['site_settings']['prizes']['1'] = '1777.77'
        candidate['overrides'] = {'AlphaPlayer': '321.45'}
        candidate['shuffle_weekly'] = True
        candidate['migrations'].pop(CALENDAR_MIGRATION, None)
        candidate['migrations'].pop(MANUAL_SHUFFLE_MIGRATION, None)
        site = candidate['site_settings']
        result = calculate({**empty(site), **normalize(SOURCE, site),
                            'updated_at': site['end_time'] + 60}, candidate, self.config)
        candidate['leaderboard_snapshots'] = dict(
            race_key=race_key(site), last_top15=result['rows'], prev_top15=[],
            updated_at=result['updated_at'])
        candidate['race_history'] = [dict(site_settings=copy.deepcopy(site),
            overrides=copy.deepcopy(candidate['overrides']),
            leaderboard_snapshots=copy.deepcopy(candidate['leaderboard_snapshots']),
            archived_at=self.now)]
        before = copy.deepcopy(candidate)
        migrated, changed = upgrade_store(candidate, self.config.site, {},
                                          empire_defaults=self.config.empiredrop)
        self.assertTrue(changed)
        for key in ('site_settings', 'overrides', 'leaderboard_snapshots', 'race_history', 'users', 'secret_key'):
            self.assertEqual(migrated[key], before[key], key)
        self.assertFalse(migrated['shuffle_weekly'])
        again, changed_again = upgrade_store(migrated, self.config.site, {},
                                             empire_defaults=self.config.empiredrop)
        self.assertFalse(changed_again)
        self.assertEqual(again, migrated)

    def test_old_backup_restores_its_exact_custom_dates_in_manual_mode(self):
        backup = self.client.get('/admin/backup').json
        backup['shuffle_weekly'] = True  # Retired legacy flag must not constrain custom dates.
        start, end = '2026-11-30T15:41', '2026-12-07T21:23'
        backup['site_settings'].update(start_time=at(start), end_time=at(end))
        backup['leaderboard_snapshots'].update(race_key=race_key(backup['site_settings']),
                                               last_top15=[], prev_top15=[], updated_at=None)
        preview = self.client.post('/admin/action', data={
            'csrf': 'test-csrf', 'action': 'preview_restore', 'tab': 'settings',
            'revision': str(self.runtime.revision),
            'backup': (io.BytesIO(json.dumps(backup).encode()), 'legacy-schedule.json'),
        }, content_type='multipart/form-data')
        self.assertEqual(preview.status_code, 200, preview.text)
        token = re.search(r'name="restore_token" value="([^"]+)"', preview.text)
        self.assertIsNotNone(token)
        response = self.client.post('/admin/action', data={
            'csrf': 'test-csrf', 'action': 'restore', 'tab': 'settings',
            'revision': str(self.runtime.revision), 'restore_token': html.unescape(token.group(1)),
        })
        self.assertEqual(response.status_code, 303, response.text)
        self.assert_window(self.client.get('/public-state').json, start, end)
        self.assertFalse(self.runtime.admin['shuffle_weekly'])
        exported = self.client.get('/admin/backup').json
        self.assertFalse(exported['shuffle_weekly'])
        self.assert_window(exported, start, end)

    def test_current_week_suggestions_do_not_publish_or_change_saved_dates(self):
        before = self.config.state_path.read_bytes()
        response = self.client.get('/admin/schedule-defaults')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json['shuffle']['start_input'], '2026-12-01T18:00')
        self.assertEqual(response.json['shuffle']['end_input'], '2026-12-08T18:00')
        self.assertEqual(self.config.state_path.read_bytes(), before)
        self.assertEqual(local_input(self.runtime.admin['site_settings']['start_time']), '2026-11-24T18:00')
        self.assertEqual(local_input(self.runtime.admin['site_settings']['end_time']), '2026-12-01T18:00')


if __name__ == '__main__':
    unittest.main()
