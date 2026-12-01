"""Provider retry budgets survive admin saves and optimistic publish conflicts."""
import copy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from config import Config, INTERVAL
from empiredrop import API_ROOT, EmpireDropBoard
from integrations import ProviderError
from storage import Store


NOW = 1796144400  # 2026-12-01 17:00 UTC, inside both configured races.


class ProviderCadenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {'APP_ENV': 'test',
                              'ADMIN_BOOTSTRAP_PASS': 'synthetic-only-password'}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.now = NOW
        self.clock = patch('time.time', side_effect=lambda: self.now)
        self.clock.start(); self.addCleanup(self.clock.stop)
        self.config = Config(Path(self.temp.name))
        self.config.credentials.update(empiredrop_public_key='synthetic-public',
                                       empiredrop_private_key='synthetic-private')
        self.store = Store(self.config)
        self.board = EmpireDropBoard(self.config, self.store)

    def change_admin(self):
        revision, admin = self.store.admin()
        admin['site_settings']['race_description'] = 'New admin edit during provider check'
        self.store.save(admin, revision)

    def test_retry_after_survives_admin_edit_during_rate_limited_request(self):
        def interrupted(_):
            self.change_admin()
            self.board.configuration_changed()
            raise ProviderError('Synthetic HTTP 429', kind='rate_limit', status=429, retry_after=600)

        with patch.object(self.board, 'fetch_details', side_effect=interrupted):
            self.board.check()
        self.assertGreaterEqual(self.board.retry_until, NOW + 600)
        self.assertGreaterEqual(self.board.not_before, NOW + 600)
        self.assertFalse(self.board.checking)
        self.assertIsNone(self.store.live('empiredrop'))  # Superseded scope was not published.
        self.board.configuration_changed()
        self.board.request_refresh()
        self.assertGreaterEqual(self.board.not_before, NOW + 600)
        with patch('empiredrop.requests.get') as request:
            with self.assertRaises(ProviderError) as error:
                self.board._request(API_ROOT)
            self.assertEqual(error.exception.kind, 'rate_limit')
            self.assertGreaterEqual(error.exception.retry_after, 600)
            request.assert_not_called()

    def test_retry_after_survives_conflict_inside_atomic_publish(self):
        original = self.store.publish

        def conflict(service, value, expected_revision=None):
            self.change_admin()
            return original(service, value, expected_revision)

        with patch.object(self.board, 'fetch_details', side_effect=ProviderError(
                'Synthetic HTTP 429', kind='rate_limit', status=429, retry_after=900)), \
                patch.object(self.store, 'publish', side_effect=conflict):
            self.board.check()
        self.assertGreaterEqual(self.board.retry_until, NOW + 900)
        self.assertGreaterEqual(self.board.not_before, NOW + 900)
        self.board.configuration_changed()
        self.assertGreaterEqual(self.board.not_before, NOW + 900)
        self.assertIsNone(self.store.live('empiredrop'))

    def test_normal_check_keeps_ninety_second_baseline_and_provider_cache_minimum(self):
        metadata = {'provider_active': True, 'cache_duration': 90, 'currency': 'USD',
                    'source_currency': 'USD', 'race_slug': self.store.admin()[1]['empiredrop_api']['race_slug'],
                    'source_mode': 'automatic_discovery', 'fx_note': 'Native USD amounts'}
        with patch.object(self.board, 'fetch_details', return_value=([], metadata)):
            self.board.check()
        self.assertEqual(INTERVAL, 90)
        self.assertEqual(self.board.interval, 90)
        self.assertEqual(self.board.next_check, NOW + 90)
        self.now += 90
        with patch.object(self.board, 'fetch_details', return_value=([], {**metadata, 'cache_duration': 300})):
            self.board.check()
        self.assertEqual(self.board.interval, 300)
        self.assertEqual(self.board.next_check, self.now + 300)
        self.assertEqual(self.store.admin()[1]['site_settings']['refresh_seconds'], 90)


if __name__ == '__main__':
    unittest.main()
