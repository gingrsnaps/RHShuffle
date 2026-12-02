"""Shuffle's admin summary shows the same top 15 as the saved ranking.

Uses a real temporary store and controlled provider replies. No external HTTP
requests, production accounts, or background workers are involved.
"""
import copy
import csv
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock, patch

try:
    import flask
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False


@unittest.skipUnless(HAS_FLASK, 'Install requirements.txt to run HTTP tests')
class ShuffleAdminTop15Tests(unittest.TestCase):
    def setUp(self):
        from wager_backend import create_app

        self.now = 1796126400  # Dec 1, 2026, noon UTC, before Tuesday's cutoff.
        clock = patch('time.time', side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {
            'APP_ENV': 'test',
            'ADMIN_BOOTSTRAP_PASS': 'synthetic-test-password',
        }, clear=True):
            self.app = create_app(Path(self.temp.name), testing=True)
        self.runtime = self.app.extensions['runtime']
        self.addCleanup(self.runtime.store.close)
        self.runtime.providers = Mock()
        self.runtime.providers.last_http_status.return_value = 200
        self.source = [
            {'username': f'PrivatePlayer{index:02}',
             'weightedWagerAmount': str((18 - index) * 100),
             'wagerAmount': str((18 - index) * 200),
             'campaignCode': 'Red'}
            for index in range(1, 18)
        ]
        self.runtime.providers.shuffle.return_value = copy.deepcopy(self.source)
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session.update(user='gingrsnaps', auth_version=1, csrf='test-csrf')

    def feed(self, query='tab=shuffle'):
        response = self.client.get('/admin/status?' + query)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json

    @staticmethod
    def names(rows):
        return [row['username'] for row in rows]

    def page(self, query):
        response = self.client.get('/admin?' + query)
        self.assertEqual(response.status_code, 200, response.text)
        return response.text

    def page_names(self, query):
        return re.findall(r'<tr data-player="([^"]+)"', self.page(query))

    def assert_slots(self, html, expected):
        positions = re.findall(r'(<tr\b[^>]*data-open-position="(\d+)"[^>]*>)(.*?)</tr>',
                               html, re.DOTALL)
        self.assertEqual([int(rank) for _, rank, _ in positions], list(expected))
        for opening, _, content in positions:
            self.assertNotIn('data-player=', opening)
            self.assertIn('Open position', content)
            self.assertNotRegex(content, r'<(?:button|a)\b|data-copy=|data-player=')
            self.assertNotIn('$0.00', content)

    def exported(self, query='view=top'):
        response = self.client.get('/admin/export.csv?' + query)
        self.assertEqual(response.status_code, 200, response.text)
        return list(csv.DictReader(io.StringIO(response.text.lstrip('\ufeff'))))

    def test_summary_renders_and_refreshes_exactly_top15_ignoring_player_filters(self):
        self.runtime.check('shuffle')
        expected = [f'PrivatePlayer{index:02}' for index in range(1, 16)]
        queries = ('tab=shuffle',
                   'tab=shuffle&view=all&q=MissingPlayer&sort=name',
                   'tab=shuffle&view=overrides&sort=raw')
        for query in queries:
            with self.subTest(query=query):
                self.assertEqual(self.page_names(query), expected)
                self.assert_slots(self.page(query), [])
                rows = self.feed(query)['participants']
                self.assertEqual(self.names(rows), expected)
                self.assertEqual([row['rank'] for row in rows], list(range(1, 16)))
        self.assertNotIn('participants', self.feed('tab=overview'))

    def test_next_status_reflects_overrides_and_new_provider_ranking(self):
        self.runtime.check('shuffle')
        self.runtime.commit(
            {**self.runtime.admin, 'overrides': {'PrivatePlayer17': '9000'}},
            self.runtime.revision,
        )
        self.now += 90
        self.runtime.check('shuffle')
        overridden = self.feed()['participants']
        self.assertEqual(overridden[0]['username'], 'PrivatePlayer17')
        self.assertEqual(overridden[0]['source'], 'override')
        self.assertEqual(overridden[0]['wager'], '$9,000.00')
        self.assertEqual(overridden[0]['original_weighted_str'], '$100.00')
        self.assertEqual(overridden[0]['raw_wager_str'], '$200.00')
        self.assertNotIn('PrivatePlayer15', self.names(overridden))

        changed = copy.deepcopy(self.source)
        changed[15]['weightedWagerAmount'] = '10000'
        self.runtime.providers.shuffle.return_value = changed
        self.now += 90
        self.runtime.check('shuffle')
        refreshed = self.feed()['participants']
        self.assertEqual(len(refreshed), 15)
        self.assertEqual(self.names(refreshed[:2]), ['PrivatePlayer16', 'PrivatePlayer17'])
        self.assertEqual(self.page_names('tab=shuffle'), self.names(refreshed))
        self.assertEqual([row['rank'] for row in refreshed], list(range(1, 16)))

    def test_empty_short_and_delayed_results_remain_truthful(self):
        from integrations import ProviderError

        for tab in ('shuffle', 'players'):
            with self.subTest(tab=tab, state='empty'):
                self.assertEqual(self.feed('tab=' + tab)['participants'], [])
                self.assertEqual(self.page_names('tab=' + tab), [])
                self.assert_slots(self.page('tab=' + tab), range(1, 16))
        self.assertEqual(self.exported(), [])

        self.runtime.providers.shuffle.return_value = self.source[:5]
        self.runtime.check('shuffle')
        for tab in ('shuffle', 'players'):
            with self.subTest(tab=tab, state='five_confirmed'):
                rows = self.feed('tab=' + tab)['participants']
                self.assertEqual(len(rows), 5)
                self.assertEqual(len(self.page_names('tab=' + tab)), 5)
                self.assert_slots(self.page('tab=' + tab), range(6, 16))
                self.assertTrue(all(row['username'] != 'Open position' for row in rows))
        exported = self.exported()
        self.assertEqual(len(exported), 5)
        self.assertEqual([row['username'] for row in exported], self.names(self.source[:5]))

        confirmed = self.feed()['participants']
        self.now += 90
        self.runtime.providers.shuffle.side_effect = ProviderError(
            'Temporary provider failure', kind='connection')
        self.runtime.check('shuffle')
        delayed = self.feed()
        self.assertEqual(delayed['participants'], confirmed)
        self.assertEqual(delayed['freshness']['state'], 'delayed')
        self.assertEqual(self.page_names('tab=shuffle'), self.names(confirmed))
        self.assert_slots(self.page('tab=shuffle'), range(6, 16))

    def test_player_management_retains_all_players_and_filters(self):
        self.runtime.check('shuffle')
        self.assertEqual(len(self.feed('tab=players')['participants']), 15)
        self.assertEqual(len(self.page_names('tab=players')), 15)
        self.assertEqual(len(self.feed('tab=players&view=all')['participants']), 17)
        self.assertEqual(len(self.page_names('tab=players&view=all')), 17)
        self.assertEqual(len(self.feed('tab=players&view=top')['participants']), 15)
        self.assertEqual(len(self.exported()), 15)
        self.assertEqual(len(self.exported('view=all')), 17)
        searched = self.feed('tab=players&view=all&q=PrivatePlayer17')['participants']
        self.assertEqual(self.names(searched), ['PrivatePlayer17'])
        self.assertEqual(searched[0]['rank'], 17)
        self.assertEqual(self.feed('tab=players&view=top&q=PrivatePlayer17')['participants'], [])

        self.runtime.providers.shuffle.return_value = self.source[:5]
        self.now += 90
        self.runtime.check('shuffle')
        for query in ('tab=players&q=PrivatePlayer01',
                      'tab=players&view=top&q=MissingPlayer',
                      'tab=players&view=all',
                      'tab=players&view=overrides'):
            with self.subTest(query=query):
                self.assert_slots(self.page(query), [])

    def test_standings_summary_explains_source_qualification_and_current_window(self):
        from race_support import fmt_et

        source = copy.deepcopy(self.source[:7])
        source[5]['weightedWagerAmount'] = '0'
        source[6]['weightedWagerAmount'] = '0.001'
        self.runtime.providers.shuffle.return_value = source
        self.runtime.check('shuffle')
        value = self.feed()
        self.assertEqual(len(value['participants']), 5)
        self.assertEqual(value['count'], 5)
        self.assertEqual(value['diagnostics']['received'], 7)
        for tab in ('shuffle', 'players'):
            html = self.page('tab=' + tab)
            for key, text in (
                ('shuffle-filled', '5'),
                ('shuffle-count', '5'),
                ('shuffle-source-count', '7'),
                ('shuffle-window', value['site']['start_et'] + ' → ' + value['site']['end_et']),
                ('shuffle-success', fmt_et(self.now)),
            ):
                with self.subTest(tab=tab, key=key):
                    contents = re.findall(r'data-provider-summary="' + key + r'"[^>]*>(.*?)<', html)
                    self.assertIn(text, contents)
            self.assert_slots(html, range(6, 16))

    def test_full_usernames_stay_in_authenticated_admin_views(self):
        self.runtime.check('shuffle')
        self.assertEqual(self.feed()['participants'][0]['username'], 'PrivatePlayer01')
        anonymous = self.app.test_client()
        private = anonymous.get('/admin/status?tab=shuffle')
        self.assertEqual(private.status_code, 401)
        self.assertNotIn('participants', private.json)
        public = anonymous.get('/public-state')
        self.assertEqual(public.status_code, 200)
        self.assertEqual(len(public.json['rows']), 15)
        self.assertEqual(public.json['interval'], 90)
        public_json = json.dumps(public.json)
        anonymous_page = anonymous.get('/admin?tab=shuffle').text
        for row in self.source:
            self.assertNotIn(row['username'], public_json)
            self.assertNotIn(row['username'], anonymous_page)


if __name__ == '__main__':
    unittest.main()
