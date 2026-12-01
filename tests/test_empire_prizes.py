"""USD announcements and top-ten rewards through the actual protected HTTP flow.

All allocations and players here are synthetic test inputs. Provider prize
amounts are deliberately not interpreted as USD. No external requests run.
"""
import copy
import json
import unittest
from unittest.mock import patch

import test_empire_publish as fixture
from empiredrop import (CURRENT_RACE_SLUG, CURRENT_RACE_URL, VERIFIED_CURRENT_RACE,
                       draft_prizes, prize_public)
from integrations import ProviderError
from wager_backend import create_app


def rewards():
    # An explicit synthetic administrator allocation, not a provider payout claim.
    amounts = ['1000', '500', '250', '100', '50', '25', '25', '25', '25', '0']
    return {str(rank): amount for rank, amount in enumerate(amounts, 1)}


class EmpirePrizeHTTPTests(unittest.TestCase):
    setUp = fixture.EmpirePublishHTTPTests.setUp
    draft = fixture.EmpirePublishHTTPTests.draft
    post = fixture.EmpirePublishHTTPTests.post
    preview = fixture.EmpirePublishHTTPTests.preview
    validated = fixture.EmpirePublishHTTPTests.validated
    publish = fixture.EmpirePublishHTTPTests.publish
    persisted = fixture.EmpirePublishHTTPTests.persisted

    def public(self):
        return self.client.get('/public-state').json['empiredrop']

    def prize_draft(self, **changes):
        return self.draft(prize_pool_usd='2000.00', prize_rewards_usd=rewards(), **changes)

    def restart(self):
        app = create_app(self.root, testing=True)
        self.addCleanup(app.extensions['runtime'].store.close)
        return app

    def test_current_advertised_pool_visible_before_provider_fetch(self):
        value = self.public()
        self.assertEqual(value['rows'], [])
        self.assertEqual(value['prize_pool']['formatted'], '$2,000.00')
        self.assertEqual(value['prize_pool']['currency'], 'USD')
        self.assertFalse(value['prize_pool']['rewards_configured'])
        self.assertEqual(value['prize_pool']['rewards'], {})
        self.assertIsNone(value['prize_pool']['paid_places'])

    def test_provider_default_currency_prizes_never_become_usd_awards(self):
        payload = fixture.provider_reply()
        payload['race']['total_prizes'] = 183659
        payload['prizes'] = [{'rank': 1, 'amount': 91830}, {'rank': 2, 'amount': 41323}]
        with patch.object(self.rt.empiredrop, '_usd_rate', side_effect=AssertionError('Native USD needs no FX.')):
            review = self.validated(reply=payload)
            response = self.publish(review)
        self.assertEqual(response.status_code, 200)
        pool = self.public()['prize_pool']
        self.assertEqual(pool['formatted'], '$2,000.00')
        self.assertEqual(pool['rewards'], {})
        self.assertNotIn('1,836.59', json.dumps(pool))
        self.assertNotIn('918.30', json.dumps(pool))

    def test_preview_keeps_published_prizes_unchanged(self):
        before = self.persisted()
        value = self.validated(self.prize_draft())
        self.assertTrue(value['prize_pool']['rewards_configured'])
        self.assertEqual(value['prize_pool']['rewards']['1'], '$1,000.00')
        self.assertEqual(value['prize_pool']['rewards']['10'], '$0.00')
        self.assertEqual(self.persisted(), before)
        self.assertFalse(self.public()['prize_pool']['rewards_configured'])

    def test_publishes_all_ten_rewards_without_changing_shuffle_or_cadence(self):
        shuffle = copy.deepcopy((self.rt.admin['site_settings'], self.rt.admin['shuffle_weekly'],
                                 self.rt.admin['overrides'], self.rt.store.live('shuffle')))
        response = self.publish(self.validated(self.prize_draft()))
        self.assertEqual(response.status_code, 200, response.text)
        state = self.client.get('/public-state').json
        pool = state['empiredrop']['prize_pool']
        self.assertEqual(pool['allocated_amount'], '2000.00')
        self.assertEqual(pool['paid_places'], 9)
        self.assertEqual(len(pool['rewards']), 10)
        self.assertEqual(len(state['empiredrop']['rows']), 8)
        self.assertEqual(state['empiredrop']['rows_limit'], 10)
        self.assertEqual(state['interval'], 90)
        self.assertEqual(state['empiredrop']['provider_race']['cache_duration'], 300)
        self.assertEqual(shuffle, (self.rt.admin['site_settings'], self.rt.admin['shuffle_weekly'],
                                  self.rt.admin['overrides'], self.rt.store.live('shuffle')))
        snapshot = self.rt.store.live('empiredrop')
        self.assertEqual(snapshot['prize_announcement']['pool_minor'], 200000)
        self.assertEqual(snapshot['prize_announcement']['rewards_minor']['10'], 0)

    def test_reward_schedule_survives_restart(self):
        self.assertEqual(self.publish(self.validated(self.prize_draft())).status_code, 200)
        before = self.public()['prize_pool']
        restored = self.restart().test_client().get('/public-state').json['empiredrop']
        self.assertEqual(restored['prize_pool'], before)
        self.assertEqual(restored['schedule']['start_time'], VERIFIED_CURRENT_RACE['start_time'])
        self.assertEqual(restored['schedule']['end_time'], VERIFIED_CURRENT_RACE['end_time'])

    def test_blank_and_zero_pool_are_explicit_persistent_choices(self):
        for raw, announced, formatted in [('', False, 'Not announced'), ('0', True, '$0.00')]:
            with self.subTest(raw=raw):
                review = self.validated(self.draft(prize_pool_usd=raw, prize_rewards_usd={str(i): '' for i in range(1, 11)}))
                self.assertEqual(self.publish(review).status_code, 200)
                pool = self.public()['prize_pool']
                self.assertEqual((pool['announced'], pool['formatted']), (announced, formatted))
                restored = self.restart().test_client().get('/public-state').json['empiredrop']['prize_pool']
                self.assertEqual(restored, pool)

    def test_another_source_does_not_inherit_current_pool_or_rewards(self):
        self.assertEqual(self.publish(self.validated(self.prize_draft())).status_code, 200)
        other = 'next-race-with-no-prize-announcement'
        review = self.validated(self.draft(race_link=other), fixture.provider_reply(other))
        self.assertFalse(review['prize_pool']['announced'])
        self.assertFalse(review['prize_pool']['rewards_configured'])
        self.assertEqual(self.public()['prize_pool']['formatted'], '$2,000.00')
        self.assertEqual(self.publish(review).status_code, 200)
        self.assertFalse(self.public()['prize_pool']['announced'])
        self.assertFalse(self.public()['prize_pool']['rewards_configured'])

    def test_different_window_cannot_inherit_current_announcement(self):
        period = {'start_time': VERIFIED_CURRENT_RACE['start_time'] + 3600,
                  'end_time': VERIFIED_CURRENT_RACE['end_time'] + 3600}
        value = draft_prizes({}, self.rt.admin, period, CURRENT_RACE_SLUG)
        self.assertFalse(prize_public(value)['announced'])
        self.assertEqual(value['rewards_minor'], {})

    def test_invalid_pool_amounts_reject_without_persistence(self):
        invalid = ['-1', 'NaN', 'Infinity', '2e3', '2000.001', '1,00', '1000000001', True, 2000.1, {}, []]
        for amount in invalid:
            with self.subTest(amount=amount):
                before = self.persisted()
                response = self.preview(self.draft(prize_pool_usd=amount))
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(self.persisted(), before)

    def test_partial_unbalanced_or_invalid_reward_schedules_reject(self):
        base = rewards()
        bad = [
            {'1': '2000'},
            {**base, '1': '999.99'},
            {**base, '10': ''},
            {**base, '11': '0'},
            {**base, '4': '-1'},
            {**base, '4': True},
            {**base, '4': '0.001'},
            [],
        ]
        for allocation in bad:
            with self.subTest(allocation=allocation):
                before = self.persisted()
                response = self.preview(self.draft(prize_pool_usd='2000', prize_rewards_usd=allocation))
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(self.persisted(), before)

    def test_paid_reward_beyond_provider_capacity_rejects(self):
        payload = fixture.provider_reply()
        payload['race']['ranks_limit'] = 8
        response = self.preview(self.prize_draft(), payload)
        self.assertEqual(response.status_code, 422)
        self.assertIn('fewer positions', response.json['error'])

    def test_invalid_allocation_does_not_wait_for_an_upstream_request(self):
        before = self.persisted()
        with patch.object(self.rt.empiredrop, '_request', side_effect=AssertionError('Invalid money must fail locally.')):
            response = self.post('/admin/empiredrop/preview', self.draft(
                prize_pool_usd='2000', prize_rewards_usd={**rewards(), '1': '1000.01'}))
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.persisted(), before)

    def test_stale_review_cannot_overwrite_a_prize_only_change(self):
        review = self.validated(self.prize_draft())
        revision, admin = self.rt.store.admin()
        admin['empiredrop_prizes'] = draft_prizes({'prize_pool_usd': '3000'}, admin,
                                                VERIFIED_CURRENT_RACE, CURRENT_RACE_SLUG)
        self.rt.commit(admin, revision, reason='synthetic-concurrent-prize-change')
        before = self.persisted()
        response = self.publish(review)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.persisted(), before)
        self.assertEqual(self.public()['prize_pool']['formatted'], '$3,000.00')

    def test_publish_ignores_unreviewed_prize_fields(self):
        review = self.validated(self.prize_draft())
        response = self.post('/admin/empiredrop/publish', {
            'validation_token': review['validation_token'], 'settings_token': review['settings_token'],
            'prize_pool_usd': '999999', 'prize_rewards_usd': {'1': '999999'},
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.public()['prize_pool']['formatted'], '$2,000.00')
        self.assertEqual(self.public()['prize_pool']['rewards']['1'], '$1,000.00')

    def test_provider_failure_retains_published_prizes_and_rows(self):
        self.assertEqual(self.publish(self.validated(self.prize_draft())).status_code, 200)
        before = self.public()
        with patch.object(self.rt.empiredrop, '_request', side_effect=ProviderError('Synthetic outage', kind='connection')):
            self.rt.empiredrop.check()
        after = self.public()
        self.assertEqual(after['prize_pool'], before['prize_pool'])
        self.assertEqual(after['rows'], before['rows'])

    def test_public_source_dates_rows_and_pool_use_one_admin_snapshot(self):
        self.assertEqual(self.publish(self.validated(self.prize_draft())).status_code, 200)
        revision, old = self.rt.store.admin()
        new = copy.deepcopy(old)
        new['empiredrop_api']['race_slug'] = 'concurrent-other-race'
        with patch.object(self.rt.store, 'admin', side_effect=[(revision, old), (revision + 1, new)]) as reader:
            public = self.rt.empiredrop.public()
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(public['source_url'], CURRENT_RACE_URL)
        self.assertEqual(public['prize_pool']['race_slug'], CURRENT_RACE_SLUG)
        self.assertEqual(len(public['rows']), 8)

    def test_private_summary_uses_one_admin_snapshot(self):
        self.assertEqual(self.publish(self.validated(self.prize_draft())).status_code, 200)
        revision, admin = self.rt.store.admin()
        with patch.object(self.rt.store, 'admin', return_value=(revision, admin)) as reader:
            state = self.rt.empiredrop.private_status()
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(state['prize_pool']['rewards']['1'], '$1,000.00')


if __name__ == '__main__':
    unittest.main()
