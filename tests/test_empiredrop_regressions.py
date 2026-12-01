"""Modern EmpireDrop regression tests; synthetic data, no live API access.

These exercise provider behavior and publishing, rather than matching source
strings. In-flight admin changes use the same optimistic revision failure as
the JSON store. Every clock is pinned so monthly rollover stays reproducible.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from decimal import Decimal
import json
import unittest
from unittest.mock import patch

import requests

from empiredrop import API_ROOT, DEFAULT_RACE, DEFAULTS, EmpireDropBoard, schedule
from integrations import ProviderError
from storage import Conflict


NOW = int(datetime(2026, 11, 29, 17, tzinfo=timezone.utc).timestamp())


def iso(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat().replace('+00:00', 'Z')


class RevisionStore:
    def __init__(self):
        self.revision = 1
        self.value = {
            'secret_key': 'unit-tests-only-' * 4,
            'site_settings': {'start_time': 1795561200, 'end_time': 1796166000},
            'empiredrop_race': copy.deepcopy(DEFAULT_RACE),
            'empiredrop_api': {},
        }
        self.saved = {}
        self.writes = []
        self.before_publish = None

    def admin(self):
        return self.revision, copy.deepcopy(self.value)

    def live(self, name):
        return copy.deepcopy(self.saved.get(name))

    def change(self, field, value):
        self.value[field] = copy.deepcopy(value)
        self.revision += 1

    def publish(self, name, value, expected_revision=None):
        if self.before_publish is not None:
            callback, self.before_publish = self.before_publish, None
            callback()
        if expected_revision is not None and expected_revision != self.revision:
            raise Conflict('Synthetic concurrent admin save.')
        self.writes.append((name, copy.deepcopy(value), expected_revision))
        self.saved[name] = copy.deepcopy(value)


class FixtureConfig:
    def __init__(self):
        self.empiredrop = copy.deepcopy(DEFAULTS)
        self.credentials = {
            'empiredrop_public_key': 'synthetic-public',
            'empiredrop_private_key': 'synthetic-private',
        }
        self.sources = {key: 'test fixture' for key in self.credentials}


class HTTPResponse:
    def __init__(self, payload=None, status=200, headers=None):
        self.payload = payload
        self.status_code = status
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size):
        yield json.dumps(self.payload).encode('utf-8')

    def json(self):
        return copy.deepcopy(self.payload)

    def close(self):
        pass


class ModernEmpireDropRegressions(unittest.TestCase):
    def setUp(self):
        clock = patch('empiredrop.time.time', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.store = RevisionStore()
        self.config = FixtureConfig()
        self.board = EmpireDropBoard(self.config, self.store)
        self.period = schedule(self.store.value, NOW)
        self.race = self.make_race('november-usd-race')

    def make_race(self, slug, currency='USD', period=None, **changes):
        period = period or self.period
        race = {
            'slug': slug, 'name': 'Synthetic Monthly Wager Race',
            'start_date': iso(period['start_time']),
            'end_date': iso(period['end_time'] - 1),
            'type': 'WAGER', 'engine': 'RANKING', 'currency': currency,
            'cache_duration': 300, 'ranks_limit': 15, 'is_active': True,
        }
        return {**race, **changes}

    def detail(self, race=None, amount=12345):
        race = race or self.race
        return {'race': race, 'ranking': [{
            'rank': 1, 'total': amount, 'unit': race['currency'],
            'user': {'hash_id': 'synthetic-player-1', 'name': 'Al******'},
        }]}

    def reply(self, races=None):
        races = [self.race] if races is None else races
        def respond(url, **kwargs):
            self.assertNotIn('/race/affiliates/', url)
            self.assertNotIn('legacy', kwargs)
            if url == API_ROOT:
                return {'races': copy.deepcopy(races)}
            for race in races:
                if isinstance(race, dict) and url == API_ROOT + '/' + str(race.get('slug')):
                    return self.detail(race)
            self.fail('Unexpected request outside the modern race selection: ' + url)
        return respond

    def successful_check(self):
        with patch.object(self.board, '_request', side_effect=self.reply()):
            self.board.check()
        self.assertEqual(self.board.saved['rows'][0]['wager'], '$123.45')
        return copy.deepcopy(self.board.saved)

    def test_default_fetch_uses_modern_list_then_details(self):
        with patch.object(self.board, '_request', side_effect=self.reply()) as request:
            with patch.object(self.board, '_usd_rate', side_effect=AssertionError('Native USD must not require FX.')):
                rows, metadata = self.board.fetch_details(self.period)
        self.assertEqual([call.args[0] for call in request.call_args_list],
                         [API_ROOT, API_ROOT + '/' + self.race['slug']])
        self.assertEqual(rows[0]['wager'], '$123.45')
        self.assertEqual(metadata['source_mode'], 'automatic_discovery')
        self.assertEqual(metadata['source_currency'], 'USD')

    def test_explicit_slug_uses_modern_details_without_discovery(self):
        self.config.empiredrop['race_slug'] = self.race['slug']
        with patch.object(self.board, '_request', return_value=self.detail()) as request:
            self.board.fetch_details(self.period)
        request.assert_called_once_with(API_ROOT + '/' + self.race['slug'])

    def test_discovery_ignores_malformed_unrelated_races(self):
        bad = [None, 7, {'slug': 'broken-date', 'type': 'WAGER', 'engine': 'RANKING',
                         'currency': 'USD', 'start_date': 'not-a-date', 'end_date': None},
               {'slug': 'missing-fields'},
               self.make_race('deposit-race', type='DEPOSIT'),
               self.make_race('raffle-race', engine='RAFFLE')]
        with patch.object(self.board, '_request', side_effect=self.reply(bad + [self.race])):
            rows, metadata = self.board.fetch_details(self.period)
        self.assertEqual(metadata['race_slug'], self.race['slug'])
        self.assertEqual(len(rows), 1)

    def test_unique_native_usd_race_is_preferred_over_matching_eur(self):
        euro = self.make_race('november-eur-race', currency='EUR')
        with patch.object(self.board, '_request', side_effect=self.reply([euro, self.race])) as request:
            with patch.object(self.board, '_usd_rate', side_effect=AssertionError('Native USD is available.')):
                rows, metadata = self.board.fetch_details(self.period)
        self.assertEqual(metadata['race_slug'], self.race['slug'])
        self.assertEqual(rows[0]['wager'], '$123.45')
        self.assertEqual(request.call_args_list[-1].args[0], API_ROOT + '/' + self.race['slug'])

    def test_two_matching_usd_races_are_not_chosen_arbitrarily(self):
        alternate = self.make_race('second-usd-race')
        with patch.object(self.board, '_request', side_effect=self.reply([self.race, alternate])) as request:
            with self.assertRaises(ProviderError) as error:
                self.board.fetch_details(self.period)
        self.assertIn(error.exception.kind, ('configuration', 'ambiguous'))
        self.assertTrue(any(word in str(error.exception).lower() for word in ('select', 'choose', 'multiple')))
        self.assertEqual([call.args[0] for call in request.call_args_list], [API_ROOT])

    def test_two_matching_eur_races_are_not_chosen_arbitrarily(self):
        races = [self.make_race('eur-a', currency='EUR'), self.make_race('eur-b', currency='EUR')]
        with patch.object(self.board, '_request', side_effect=self.reply(races)) as request:
            with self.assertRaises(ProviderError):
                self.board.fetch_details(self.period)
        self.assertEqual(request.call_count, 1)

    def test_no_running_race_has_actionable_admin_error(self):
        with patch.object(self.board, '_request', side_effect=self.reply([])):
            self.board.check()
        status = self.board.private_status()
        self.assertFalse(status['rows'])
        self.assertEqual(status['updated_at'], 0)
        self.assertTrue(status['error'])
        self.assertTrue(status.get('next_action'))
        self.assertTrue(any(word in (status['error'] + ' ' + status['next_action']).lower()
                            for word in ('race', 'schedule', 'slug')))

    def test_date_match_accepts_exclusive_or_previous_second_only(self):
        for delta in (0, -1):
            with self.subTest(end_delta=delta):
                race = self.make_race('valid-end', end_date=iso(self.period['end_time'] + delta))
                self.assertTrue(self.board._dates_match(race, self.period))
        for delta in (-3600, -3599, -60, -2, 1, 59, 3599, 3600):
            with self.subTest(end_delta=delta):
                race = self.make_race('wrong-end', end_date=iso(self.period['end_time'] + delta))
                self.assertFalse(self.board._dates_match(race, self.period))

    def test_one_minute_start_difference_is_a_different_race(self):
        for delta in (-60, -1, 1, 60):
            with self.subTest(start_delta=delta):
                race = self.make_race('wrong-start', start_date=iso(self.period['start_time'] + delta))
                self.assertFalse(self.board._dates_match(race, self.period))

    def test_timezone_naive_provider_date_is_rejected(self):
        with self.assertRaises(ProviderError):
            self.board._epoch('2026-11-28T23:00:00')

    def test_provider_offset_is_resolved_to_utc(self):
        self.assertEqual(self.board._epoch('2026-11-28T18:00:00-05:00'),
                         self.period['start_time'])

    def test_selected_slug_cache_is_reused_within_same_period(self):
        with patch.object(self.board, '_request', side_effect=self.reply()) as request:
            self.board.check()
            self.board.check()
        urls = [call.args[0] for call in request.call_args_list]
        self.assertEqual(urls.count(API_ROOT), 1)
        self.assertEqual(urls.count(API_ROOT + '/' + self.race['slug']), 2)

    def test_monthly_rollover_discovers_new_slug(self):
        next_now = self.period['end_time'] + 1
        next_period = schedule(self.store.value, next_now)
        next_race = self.make_race('december-usd-race', period=next_period)
        with patch.object(self.board, '_request', side_effect=self.reply()) as first:
            self.board.check()
        with patch('empiredrop.time.time', return_value=next_now):
            with patch.object(self.board, '_request', side_effect=self.reply([next_race])) as second:
                self.board.check()
            self.assertEqual(self.board.public()['schedule']['start_time'], next_period['start_time'])
        self.assertEqual(first.call_args_list[-1].args[0], API_ROOT + '/' + self.race['slug'])
        self.assertEqual([call.args[0] for call in second.call_args_list],
                         [API_ROOT, API_ROOT + '/' + next_race['slug']])
        self.assertEqual(self.board.saved['race_slug'], next_race['slug'])

    def test_failed_fetch_keeps_last_confirmed_amounts_and_success_time(self):
        before = self.successful_check()
        with patch('empiredrop.time.time', return_value=NOW + 90):
            with patch.object(self.board, '_request', side_effect=ProviderError('Synthetic outage', kind='connection')):
                self.board.check()
        self.assertEqual(self.board.saved['rows'], before['rows'])
        self.assertEqual(self.board.saved['updated_at'], before['updated_at'])
        self.assertEqual(self.board.saved['attempt_at'], NOW + 90)
        self.assertEqual(self.board.saved['error_kind'], 'connection')
        self.assertTrue(self.board.private_status().get('next_action'))

    def test_inflight_slug_change_cannot_publish_old_provider_rows(self):
        before = self.successful_check()
        def changed_while_reading(url, **kwargs):
            self.store.change('empiredrop_api', {'race_slug': 'different-usd-race'})
            return self.detail(amount=999999)
        with patch.object(self.board, '_request', side_effect=changed_while_reading):
            self.board.check()
        self.assertEqual(self.store.saved['empiredrop']['rows'], before['rows'])
        self.assertNotEqual(self.board.saved['rows'][0]['wager'], '$9,999.99')
        self.assertFalse(self.board.checking)

    def test_inflight_schedule_change_cannot_publish_old_provider_rows(self):
        before = self.successful_check()
        def changed_while_reading(url, **kwargs):
            self.store.change('empiredrop_race', {
                'mode': 'custom', 'start_time': self.period['start_time'] + 86400,
                'end_time': self.period['end_time'] + 86400,
            })
            return self.detail(amount=999999)
        with patch.object(self.board, '_request', side_effect=changed_while_reading):
            self.board.check()
        self.assertEqual(self.store.saved['empiredrop']['rows'], before['rows'])
        self.assertEqual(self.board.public()['rows'], [])
        self.assertFalse(self.board.checking)

    def test_atomic_revision_guard_catches_save_immediately_before_publish(self):
        before = self.successful_check()
        self.store.before_publish = lambda: self.store.change('empiredrop_api', {'race_slug': 'different-usd-race'})
        with patch.object(self.board, '_request', return_value=self.detail(amount=999999)):
            self.board.check()
        self.assertEqual(self.store.saved['empiredrop']['rows'], before['rows'])
        self.assertEqual(self.board.saved['rows'], before['rows'])
        self.assertFalse(self.board.checking)

    def test_http_429_preserves_retry_after(self):
        response = HTTPResponse(status=429, headers={'Retry-After': '420'})
        with patch('empiredrop.requests.get', return_value=response):
            with self.assertRaises(ProviderError) as error:
                self.board._request(API_ROOT)
        self.assertEqual(error.exception.status, 429)
        self.assertEqual(error.exception.kind, 'rate_limit')
        self.assertEqual(error.exception.retry_after, 420)

    def test_rate_limit_keeps_board_and_publishes_admin_status(self):
        before = self.successful_check()
        response = HTTPResponse(status=429, headers={'Retry-After': '420'})
        with patch('empiredrop.requests.get', return_value=response):
            self.board.check()
        self.assertEqual(self.board.saved['rows'], before['rows'])
        self.assertGreaterEqual(self.board.interval, 420)
        status = self.board.private_status()
        self.assertEqual(status.get('http_status'), 429)
        self.assertTrue(status.get('next_action'))

    def test_modern_headers_and_redirect_behavior(self):
        with patch('empiredrop.requests.get', return_value=HTTPResponse({'races': []})) as get:
            self.board._request(API_ROOT)
        self.assertEqual(get.call_args.args[0], API_ROOT)
        self.assertEqual(get.call_args.kwargs['headers']['X-Public-Key'], 'synthetic-public')
        self.assertEqual(get.call_args.kwargs['headers']['X-Private-Key'], 'synthetic-private')
        self.assertFalse(get.call_args.kwargs['allow_redirects'])
        self.assertNotIn('start_timestamp', get.call_args.kwargs.get('params') or {})

    def test_native_usd_does_not_use_exchange_service(self):
        with patch.object(self.board, '_usd_rate', side_effect=AssertionError('No currency conversion needed.')):
            rows, metadata = self.board._as_usd([
                {'native_minor': 12550, 'rank': 1, 'source_rank': 1, 'username': 'Sample', 'provider_id': 'a'}
            ], {'currency': 'USD'})
        self.assertEqual(rows[0]['wager'], '$125.50')
        self.assertEqual(metadata['source_currency'], 'USD')

    def test_eur_conversion_uses_minor_units_and_decimal_rounding(self):
        with patch.object(self.board, '_usd_rate', return_value=(Decimal('1.10'), '2026-11-27', NOW)):
            rows, metadata = self.board._as_usd([
                {'native_minor': 12345, 'rank': 1, 'source_rank': 1, 'username': 'Sample', 'provider_id': 'a'}
            ], {'currency': 'EUR'})
        self.assertEqual(rows[0]['wager'], '$135.80')
        self.assertEqual(metadata['currency'], 'USD')
        self.assertEqual(metadata['source_currency'], 'EUR')
        self.assertEqual(metadata['fx_rate'], '1.10')

    def test_recent_cached_exchange_rate_survives_fx_service_outage(self):
        self.board.fx_cache = {'fx_rate': '1.10', 'fx_date': '2026-11-27', 'fx_checked_at': NOW - 86400}
        with patch('empiredrop.requests.get', side_effect=requests.ConnectionError('Synthetic outage')):
            rate, asof, checked = self.board._usd_rate()
        self.assertEqual(rate, Decimal('1.10'))
        self.assertEqual(asof, '2026-11-27')
        self.assertEqual(checked, NOW - 86400)

    def test_ancient_rate_cannot_be_refreshed_by_recent_check_timestamp(self):
        self.board.fx_cache = {'fx_rate': '1.10', 'fx_date': '2020-01-01', 'fx_checked_at': NOW - 1}
        with patch('empiredrop.requests.get', side_effect=requests.ConnectionError('Synthetic outage')):
            with self.assertRaises(ProviderError) as error:
                self.board._usd_rate()
        self.assertEqual(error.exception.kind, 'currency')

    def test_stale_or_future_rate_response_is_rejected(self):
        for date in ('2020-01-01', '2026-12-15', '2026-02-30'):
            with self.subTest(date=date):
                self.board.fx_cache = {}
                data = {'base': 'EUR', 'quote': 'USD', 'rate': 1.10, 'date': date}
                with patch('empiredrop.requests.get', return_value=HTTPResponse(data)):
                    with self.assertRaises(ProviderError):
                        self.board._usd_rate()

    def test_currency_failure_preserves_previous_usd_board(self):
        before = self.successful_check()
        euro = self.make_race(self.race['slug'], currency='EUR')
        with patch.object(self.board, '_request', return_value=self.detail(euro)):
            with patch.object(self.board, '_usd_rate', side_effect=ProviderError('No verified exchange rate', kind='currency')):
                self.board.check()
        self.assertEqual(self.board.saved['rows'], before['rows'])
        self.assertEqual(self.board.saved['updated_at'], before['updated_at'])
        self.assertEqual(self.board.saved['error_kind'], 'currency')

    def test_old_eur_display_cache_is_never_relabelled_usd(self):
        self.successful_check()
        self.board.saved['rows'][0]['wager'] = '€123.45'
        public = self.board.public()
        self.assertEqual(public['rows'], [])
        self.assertEqual(public['currency'], 'USD')
        self.assertIn('currency', self.board.private_status()['error_kind'])

    def test_public_projection_contains_no_keys_or_provider_player_identifier(self):
        self.successful_check()
        public = json.dumps(self.board.public())
        for private in ('synthetic-private', 'synthetic-public', 'synthetic-player-1', 'unit-tests-only-'):
            self.assertNotIn(private, public)
        self.assertEqual(self.board.public()['rows'][0]['wager'], '$123.45')


if __name__ == '__main__':
    unittest.main()
