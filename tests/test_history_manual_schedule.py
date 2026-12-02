"""Saved Shuffle dates and exact-window history, without provider HTTP traffic."""
import copy
from datetime import datetime
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock, patch

from config import Config
from integrations import ProviderError
from race import calculate, empty, normalize
from race_support import EASTERN, race_key
from storage import Store
from weekly_history import WeeklyHistory, clean_history, completed_weeks


def at(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=EASTERN).timestamp())


class ManualScheduleHistoryTests(unittest.TestCase):
    def setUp(self):
        self.now = at('2026-12-02T12:00')
        self.clock = patch('time.time', side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {
            'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'synthetic-history-only',
            'SHUFFLE_API_KEY': 'synthetic-key-no-network',
        }, clear=True):
            self.config = Config(Path(self.temp.name))
            self.store = Store(self.config)
        self.addCleanup(self.store.close)
        self.providers = Mock()
        self.providers.shuffle.return_value = [
            {'username': 'HistoryPrivatePlayer', 'weightedWagerAmount': '123.45',
             'wagerAmount': '246.90', 'campaignCode': 'Red'},
        ]
        self.history = WeeklyHistory(self.config, self.store, self.providers)

    def save_window(self, start, end, *, updated_at=None):
        revision, admin = self.store.admin()
        admin['site_settings'].update(start_time=start, end_time=end)
        admin['shuffle_weekly'] = False
        incoming = normalize(self.providers.shuffle.return_value, admin['site_settings'])
        snapshot = calculate({**empty(admin['site_settings']), **incoming,
                              'updated_at': updated_at or end - 60,
                              'attempt_at': updated_at or end - 60, 'ok': True},
                             admin, self.config)
        self.store.save(admin, revision, snapshot=snapshot)
        return admin, snapshot

    def archive_and_publish_next(self, admin, snapshot):
        revision, current = self.store.admin()
        current['race_history'].append({
            'site_settings': copy.deepcopy(admin['site_settings']),
            'overrides': copy.deepcopy(admin['overrides']),
            'leaderboard_snapshots': {
                'race_key': race_key(admin['site_settings']),
                'last_top15': copy.deepcopy(snapshot['rows'][:15]),
                'prev_top15': [], 'updated_at': snapshot['updated_at'],
            },
            'archived_at': self.now,
        })
        current['site_settings'].update(start_time=self.now, end_time=self.now + 7 * 86400)
        current['site_settings']['prizes']['1'] = '9999'
        self.store.save(current, revision, snapshot=empty(current['site_settings']))

    def test_closed_live_snapshot_is_visible_before_any_history_worker_check(self):
        self.save_window(at('2026-11-24T18:00'), at('2026-12-01T18:00'))
        before = self.config.state_path.read_bytes()
        result = self.history.public(now=self.now)
        week = result['selected']
        self.assertEqual(week['id'], '2026-12-01')
        self.assertEqual(week['origin'], 'snapshot')
        self.assertEqual(week['status'], 'partial')
        self.assertEqual(week['rows'][0]['wager'], '$123.45')
        self.assertEqual(week['rows'][0]['username'], 'Hi******')
        self.assertNotIn('HistoryPrivatePlayer', repr(result))
        self.assertIn('awaiting confirmation', week['message'])
        self.assertEqual(result['interval'], 90)
        self.providers.shuffle.assert_not_called()
        self.assertEqual(before, self.config.state_path.read_bytes())

    def test_saved_custom_archive_is_selectable_with_its_own_dates_and_prizes(self):
        start, end = at('2026-11-25T15:00'), at('2026-12-02T07:00')
        admin, snapshot = self.save_window(start, end)
        original_prize = '$1,800.00'
        self.archive_and_publish_next(admin, snapshot)
        result = self.history.public(now=self.now)
        custom = next(row for row in result['weeks'] if row['start_time'] == start and row['end_time'] == end)
        selected = self.history.public(custom['id'], now=self.now)['selected']
        self.assertEqual(selected['id'], f'race-{start}-{end}')
        self.assertEqual(selected['cadence'], 'Saved race dates')
        self.assertEqual(selected['rows'][0]['wager'], '$123.45')
        self.assertEqual(selected['rows'][0]['prize'], original_prize)
        self.assertNotIn('$9,999.00', repr(selected))
        self.assertEqual(selected['origin'], 'snapshot')
        self.providers.shuffle.assert_not_called()

    def test_custom_worker_queries_exact_dates_and_timeout_retains_saved_results(self):
        start, end = at('2026-11-25T15:00'), at('2026-12-02T07:00')
        admin, snapshot = self.save_window(start, end)
        self.archive_and_publish_next(admin, snapshot)
        before = self.store.admin()[1]['site_settings']
        self.history.check(self.now)
        requested = [call.args[0] for call in self.providers.shuffle.call_args_list]
        self.assertTrue(any((site['start_time'], site['end_time']) == (start, end) for site in requested))
        self.assertTrue(all(site['end_time'] <= self.now for site in requested))
        identifier = f'race-{start}-{end}'
        confirmed = self.history.public(identifier, self.now)['selected']
        self.assertEqual(confirmed['origin'], 'shuffle')
        self.assertEqual(confirmed['status'], 'ready')
        self.assertEqual(self.store.admin()[1]['site_settings'], before)
        self.now += 61
        self.providers.shuffle.side_effect = ProviderError('Synthetic timeout', kind='timeout')
        self.history.request_refresh()
        self.history.check(self.now)
        delayed = self.history.public(identifier, self.now)['selected']
        self.assertEqual(delayed['status'], 'delayed')
        self.assertEqual(delayed['rows'], confirmed['rows'])
        self.assertEqual(delayed['updated_at'], confirmed['updated_at'])
        self.assertEqual(self.store.admin()[1]['site_settings'], before)

    def test_history_job_coalesces_overlapping_processes(self):
        self.save_window(at('2026-11-24T18:00'), at('2026-12-01T18:00'))
        with self.store.job('weekly_history') as acquired:
            self.assertTrue(acquired)
            self.assertEqual(self.history.check(self.now), 60)
        self.providers.shuffle.assert_not_called()

    def test_cache_accepts_exact_custom_periods_but_rejects_mislabeled_ids(self):
        start, end = at('2026-11-25T15:00'), at('2026-12-02T07:00')
        self.save_window(start, end)
        self.history.check(self.now)
        saved = self.store.live('weekly_history')
        self.assertEqual(clean_history(saved), saved)
        custom = next(row for row in saved['weeks'] if row['id'] == f'race-{start}-{end}')
        invalid = copy.deepcopy(custom)
        invalid['id'] = '2026-12-01'
        with self.assertRaises(ValueError):
            clean_history({'version': 1, 'weeks': [invalid]})

    def test_latest_exact_window_context_keeps_snapshot_overrides_and_prizes_together(self):
        start, end = at('2026-11-25T15:00'), at('2026-12-02T07:00')
        admin, snapshot = self.save_window(start, end)
        self.archive_and_publish_next(admin, snapshot)
        revision, current = self.store.admin()
        latest = copy.deepcopy(current['race_history'][-1])
        latest['overrides'] = {'LatestArchivePlayer': '400'}
        latest['site_settings']['prizes']['1'] = '111'
        latest_rows = calculate(snapshot, latest, self.config)['rows']
        latest['leaderboard_snapshots']['last_top15'] = latest_rows
        # Saving an override does not change the last provider-confirmed time.
        self.assertEqual(latest['leaderboard_snapshots']['updated_at'], snapshot['updated_at'])
        current['race_history'].append(latest)
        self.store.save(current, revision, snapshot=empty(current['site_settings']))
        identifier = f'race-{start}-{end}'
        selected = self.history.public(identifier, self.now)['selected']
        self.assertEqual(selected['rows'][0]['username'], 'La******')
        self.assertEqual(selected['rows'][0]['wager'], '$400.00')
        self.assertEqual(selected['rows'][0]['prize'], '$111.00')

        revision, current = self.store.admin()
        current['site_settings'] = copy.deepcopy(admin['site_settings'])
        current['site_settings']['prizes']['1'] = '222'
        current['overrides'] = {'HistoryPrivatePlayer': '999'}
        current_snapshot = calculate(snapshot, current, self.config)
        self.store.save(current, revision, snapshot=current_snapshot)
        selected = self.history.public(identifier, self.now)['selected']
        self.assertEqual(selected['rows'][0]['username'], 'Hi******')
        self.assertEqual(selected['rows'][0]['wager'], '$999.00')
        self.assertEqual(selected['rows'][0]['prize'], '$222.00')

    def test_scope_change_uses_exact_snapshot_without_borrowing_another_period(self):
        self.save_window(at('2026-11-24T18:00'), at('2026-12-01T18:00'))
        self.history.check(self.now)
        self.config.credentials['shuffle_api_key'] = 'second-synthetic-key-no-network'
        before = self.config.state_path.read_bytes()
        with patch.object(self.store, 'admin', side_effect=AssertionError('Use one consistent document')), \
             patch.object(self.store, 'live', side_effect=AssertionError('Use one consistent document')):
            selected = self.history.public('2026-12-01', self.now)['selected']
            other = self.history.public('2026-11-24', self.now)['selected']
        self.assertEqual(selected['origin'], 'snapshot')
        self.assertEqual(selected['rows'][0]['wager'], '$123.45')
        self.assertEqual(other['rows'], [])
        self.assertEqual(other['status'], 'loading')
        self.assertEqual(before, self.config.state_path.read_bytes())

    def test_long_custom_period_renders_one_period_without_invalid_navigation(self):
        from wager_backend import create_app

        start, end = at('2026-11-01T12:00'), at('2026-12-02T07:00')
        self.save_window(start, end)
        identifier = f'race-{start}-{end}'
        self.assertEqual(len(self.history.public(now=self.now)['weeks']), 1)
        with patch.dict(os.environ, {'APP_ENV': 'test'}, clear=True):
            app = create_app(Path(self.temp.name), testing=True)
        self.addCleanup(app.extensions['runtime'].store.close)
        client = app.test_client()
        before = self.config.state_path.read_bytes()
        with patch.object(app.extensions['runtime'].providers, 'shuffle') as provider:
            page = client.get('/history?week=' + identifier)
            feed = client.get('/history-state?week=' + identifier)
            provider.assert_not_called()
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual(feed.status_code, 200, feed.text)
        self.assertEqual(len(feed.json['weeks']), 1)
        self.assertEqual(feed.json['selected']['id'], identifier)
        self.assertEqual(feed.json['interval'], 90)
        for link in ('historyPrevious', 'historyNext'):
            tag = re.search(r'<a\b[^>]*id="' + link + r'"[^>]*>', page.text)
            self.assertIsNotNone(tag)
            self.assertIn('aria-disabled="true"', tag.group())
            self.assertNotIn('href=', tag.group())
        self.assertIn('Saved race dates', page.text)
        self.assertIn('Saved standings', page.text)
        self.assertNotIn('HistoryPrivatePlayer', page.text)
        self.assertEqual(before, self.config.state_path.read_bytes())

    def test_weekly_history_boundaries_keep_eastern_time_across_daylight_saving(self):
        spring = completed_weeks(at('2026-03-10T18:00'))[0]
        autumn = completed_weeks(at('2026-11-03T18:00'))[0]
        self.assertEqual(spring['end_time'] - spring['start_time'], 167 * 3600)
        self.assertEqual(autumn['end_time'] - autumn['start_time'], 169 * 3600)
        for week in (spring, autumn):
            self.assertEqual(datetime.fromtimestamp(week['end_time'], EASTERN).hour, 18)


if __name__ == '__main__':
    unittest.main()
