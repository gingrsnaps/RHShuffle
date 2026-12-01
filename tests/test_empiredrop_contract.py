"""Behavioral checks for the supported EmpireDrop partner response contract."""
import copy
from datetime import datetime, timezone
from decimal import Decimal
import json
import unittest
from unittest.mock import patch

import requests

from empiredrop import API_ROOT, DEFAULTS, EmpireDropBoard, schedule, schedule_token, validate_settings
from integrations import ProviderError
from test_empiredrop_regressions import NOW, RevisionStore, FixtureConfig, HTTPResponse, iso


class PartnerContractTests(unittest.TestCase):
    def setUp(self):
        clock = patch('empiredrop.time.time', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.store, self.config = RevisionStore(), FixtureConfig()
        self.config.empiredrop['race_slug'] = 'monthly-wagers'
        self.board = EmpireDropBoard(self.config, self.store)
        self.site = schedule(self.store.value)
        self.race = dict(slug='monthly-wagers', name='Monthly wagers', type='WAGER', engine='RANKING',
                         currency='USD', start_date=iso(self.site['start_time']),
                         end_date=iso(self.site['end_time']-1), is_active=True,
                         cache_duration=90, ranks_limit=15)
        self.entry = dict(rank=1, total=12345, unit='USD',
                          user={'hash_id': 'synthetic-player', 'name': 'Al******'})

    def payload(self, entries=None, **race_changes):
        return dict(race={**self.race, **race_changes},
                    ranking=[self.entry] if entries is None else entries)

    def test_deposit_and_raffle_are_not_wagers(self):
        for change in ({'type': 'DEPOSIT'}, {'engine': 'RAFFLE'}):
            with self.subTest(change=change), self.assertRaises(ProviderError) as error:
                self.board._parse_detail(self.payload(**change), self.site)
            self.assertEqual(error.exception.kind, 'race_type')

    def test_invalid_amount_or_unit_rejects_entire_response(self):
        for changes in ({'total': '123'}, {'total': -1}, {'total': True}, {'total': 1.5},
                        {'total': 10**21}, {'unit': 'TICKETS'}, {'unit': 'EUR'},
                        {'rank': 0}, {'rank': True}):
            with self.subTest(changes=changes), self.assertRaises(ProviderError):
                self.board._parse_detail(self.payload([{**self.entry, **changes}]), self.site)

    def test_invalid_identity_rejects_entire_response(self):
        for user in ({'hash_id': '', 'name': 'A'}, {'hash_id': 'a', 'name': ''},
                     {'hash_id': 15, 'name': 'A'}, {'name': 'A'}, None):
            with self.subTest(user=user), self.assertRaises(ProviderError):
                self.board._parse_detail(self.payload([{**self.entry, 'user': user}]), self.site)

    def test_duplicate_identity_is_not_counted_twice(self):
        with self.assertRaises(ProviderError):
            self.board._parse_detail(self.payload([self.entry, self.entry]), self.site)

    def test_tied_rank_keeps_each_player_in_its_own_slot(self):
        second = {**self.entry, 'user': {'hash_id': 'player-two', 'name': 'Bo******'}}
        with patch.object(self.board, '_request', return_value=self.payload([self.entry, second])):
            rows, meta = self.board.fetch_details(self.site)
        self.assertEqual([r['source_rank'] for r in rows], [1, 1])
        self.assertEqual([r['rank'] for r in rows], [1, 2])
        self.assertEqual([r['wager'] for r in rows], ['$123.45', '$123.45'])

    def test_unexpected_slug_is_rejected(self):
        with patch.object(self.board, '_request', return_value=self.payload(slug='another-race')):
            with self.assertRaises(ProviderError) as error:
                self.board.fetch_details(self.site)
        self.assertEqual(error.exception.kind, 'format')

    def test_malformed_success_response_preserves_previous_results(self):
        with patch.object(self.board, '_request', return_value=self.payload()):
            self.board.check()
        previous = copy.deepcopy(self.board.saved)
        for bad in ({}, {'race': self.race, 'ranking': None}, {'race': None, 'ranking': []}):
            with self.subTest(bad=bad), patch.object(self.board, '_request', return_value=bad):
                self.board.check()
            self.assertEqual(self.board.saved['rows'], previous['rows'])
            self.assertEqual(self.board.saved['updated_at'], previous['updated_at'])

    def test_closed_race_keeps_last_confirmed_standings(self):
        with patch.object(self.board, '_request', return_value=self.payload()):
            self.board.check()
        previous = copy.deepcopy(self.board.saved)
        with patch.object(self.board, '_request', return_value=self.payload([], is_active=False)):
            self.board.check()
        self.assertEqual(self.board.saved['rows'], previous['rows'])
        self.assertEqual(self.board.saved['updated_at'], previous['updated_at'])
        self.assertEqual(self.board.saved['error_kind'], 'closed')
        self.assertIn('Race closed', self.board.public()['label'])

    def test_unchanged_success_advances_confirmed_time_only(self):
        with patch.object(self.board, '_request', return_value=self.payload()):
            self.board.check()
            with patch('empiredrop.time.time', return_value=NOW+90):
                self.board.check()
        self.assertEqual(self.board.saved['updated_at'], NOW+90)
        self.assertEqual(self.board.saved['changed_at'], NOW)
        self.assertEqual(self.board.saved['error'], '')

    def test_valid_empty_active_ranking_is_not_an_outage(self):
        with patch.object(self.board, '_request', return_value=self.payload([])):
            self.board.check()
        self.assertEqual(self.board.saved['rows'], [])
        self.assertEqual(self.board.saved['updated_at'], NOW)
        self.assertEqual(self.board.saved['error'], '')

    def test_empty_eur_race_does_not_need_an_exchange_lookup(self):
        with patch.object(self.board, '_usd_rate', side_effect=AssertionError('No amount to convert')):
            rows, metadata = self.board._as_usd([], {'currency': 'EUR'})
        self.assertEqual(rows, [])
        self.assertEqual(metadata['currency'], 'USD')

    def test_cache_interval_is_never_faster_than_90_seconds(self):
        for cache, expected in ((0, 90), (60, 90), (300, 300), (7200, 7200)):
            with self.subTest(cache=cache), patch.object(self.board, '_request',
                                                       return_value=self.payload(cache_duration=cache)):
                self.board.check()
            self.assertEqual(self.board.interval, expected)
            self.assertEqual(self.board.next_check, NOW+expected)

    def test_future_race_does_not_call_provider(self):
        self.store.value['empiredrop_race'] = {
            'mode': 'custom', 'start_time': NOW+3600, 'end_time': NOW+86400}
        with patch.object(self.board, '_request', side_effect=AssertionError('Race has not started')):
            self.board.check()
        self.assertEqual(self.board.public()['state'], 'upcoming')
        self.assertEqual(self.board.public()['rows'], [])

    def test_credentials_change_cannot_publish_an_inflight_old_response(self):
        def reply(url):
            self.config.credentials['empiredrop_private_key'] = 'another-test-key'
            return self.payload()
        with patch.object(self.board, '_request', side_effect=reply):
            self.board.check()
        self.assertFalse(self.store.writes)
        self.assertFalse(self.board.checking)

    def test_official_headers_are_not_configurable(self):
        migrated = validate_settings({'public_header': 'Authorization', 'private_header': '',
                                     'api_url': 'https://untrusted.invalid/old-adapter',
                                     'currency': 'EUR', 'wager_divisor': 'NaN', 'wager_field': 'old.field'})
        self.assertEqual(migrated, DEFAULTS)
        self.assertEqual(migrated['api_url'], API_ROOT)
        self.assertEqual(migrated['race_slug'], '')

    def test_saved_explicit_slug_survives_obsolete_option_cleanup(self):
        result = validate_settings({'race_slug': 'monthly-wagers', 'start_param': 'obsolete.invalid',
                                    'record_mode': 'transactions', 'verified_contract': False})
        self.assertEqual(result, {**DEFAULTS, 'race_slug': 'monthly-wagers'})

    def test_invalid_slug_and_unknown_settings_fail_cleanly(self):
        for settings in ({'race_slug': '../x'}, {'race_slug': 'https://example.test'},
                         {'secret_key': 'not-allowed'}, []):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                validate_settings(settings)

    def test_monthly_edit_token_survives_natural_rollover(self):
        before = schedule_token(self.store.value, NOW)
        after = schedule_token(self.store.value, self.site['end_time']+1)
        self.assertEqual(before, after)
        self.store.value['empiredrop_race'] = {
            'mode': 'custom', 'start_time': self.site['start_time'], 'end_time': self.site['end_time']}
        self.assertNotEqual(before, schedule_token(self.store.value))

    def test_requests_never_accept_another_host_or_deprecated_route(self):
        for url in ('https://evil.invalid/races', API_ROOT+'/../old',
                    'https://api.empiredrop.com/api/v1/race/affiliates/test', API_ROOT+'?secret=x'):
            with self.subTest(url=url), patch('empiredrop.requests.get') as get:
                with self.assertRaises(ProviderError):
                    self.board._request(url)
                get.assert_not_called()

    def test_http_errors_and_redirects_have_safe_categories(self):
        for code, kind in ((301, 'http'), (401, 'access'), (403, 'access'), (404, 'not_found'), (503, 'http')):
            with self.subTest(code=code), patch('empiredrop.requests.get', return_value=HTTPResponse(status=code)):
                with self.assertRaises(ProviderError) as error:
                    self.board._request(API_ROOT)
            self.assertEqual(error.exception.kind, kind)
            self.assertEqual(error.exception.status, code)

    def test_timeout_is_distinct_from_connection_failure(self):
        with patch('empiredrop.requests.get', side_effect=requests.ReadTimeout('synthetic')):
            with self.assertRaises(ProviderError) as error:
                self.board._request(API_ROOT)
        self.assertEqual(error.exception.kind, 'timeout')

    def test_invalid_json_is_not_empty_ranking_success(self):
        response = HTTPResponse()
        response.iter_content = lambda size: iter([b'<html>unavailable</html>'])
        with patch('empiredrop.requests.get', return_value=response):
            with self.assertRaises(ProviderError) as error:
                self.board._request(API_ROOT)
        self.assertEqual(error.exception.kind, 'format')

    def test_large_response_is_bounded(self):
        response = HTTPResponse()
        response.iter_content = lambda size: iter([b'x'*(4*1024*1024+1)])
        with patch('empiredrop.requests.get', return_value=response):
            with self.assertRaises(ProviderError):
                self.board._request(API_ROOT)

    def test_fx_response_is_cached_with_a_valid_reference_date(self):
        payload = dict(base='EUR', quote='USD', rate=1.10, date='2026-11-27')
        with patch('empiredrop.requests.get', return_value=HTTPResponse(payload)) as get:
            first = self.board._usd_rate()
            second = self.board._usd_rate()
        self.assertEqual(first[0], Decimal('1.1'))
        self.assertEqual(first, second)
        self.assertEqual(get.call_count, 1)
        self.assertNotIn('X-Private-Key', get.call_args.kwargs['headers'])

    def test_fx_rejects_wrong_pair_and_non_finite_rate(self):
        for changes in ({'base': 'GBP'}, {'quote': 'EUR'}, {'rate': 'NaN'}, {'rate': 'Infinity'}, {'rate': 0}):
            payload = dict(base='EUR', quote='USD', rate=1.10, date='2026-11-27')
            payload.update(changes)
            with self.subTest(changes=changes), patch('empiredrop.requests.get', return_value=HTTPResponse(payload)):
                with self.assertRaises(ProviderError):
                    self.board._usd_rate()


if __name__ == '__main__':
    unittest.main()

