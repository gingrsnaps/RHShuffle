"""Exercise real admin, public and recovery paths with isolated provider responses."""
import copy
import re
import unittest
from unittest.mock import patch

import test_empire_publish as fixture
from config import Config
from empiredrop import API_ROOT, CURRENT_RACE_SLUG, CURRENT_RACE_URL
from integrations import ProviderError
from test_empire_prizes import rewards
from wager_backend import create_app

END = fixture.END
FEED = '/history-state?provider=empiredrop'
PAGE = '/history?provider=empiredrop'
LOOKUP = '/admin/empiredrop/history'


def result(slug=CURRENT_RACE_SLUG):
    data = fixture.provider_reply(slug)
    data['race'].update(number=42, is_active=False)
    for index, uid in enumerate(('000003142', 'A_bC-02')):
        data['ranking'][index]['user'].update(hash_id=uid, name='Same player name')
        data['ranking'][index]['shared_data'] = {'steam_id': 'never-the-player-id'}
    return data


class EmpireHistoryTests(unittest.TestCase):
    draft = fixture.EmpirePublishHTTPTests.draft
    post = fixture.EmpirePublishHTTPTests.post
    preview = fixture.EmpirePublishHTTPTests.preview
    validated = fixture.EmpirePublishHTTPTests.validated
    publish = fixture.EmpirePublishHTTPTests.publish
    persisted = fixture.EmpirePublishHTTPTests.persisted

    def setUp(self):
        fixture.EmpirePublishHTTPTests.setUp(self)
        self.now = END - 600
        self.sign_in(self.client)
        self.public = self.app.test_client()
        self.board = self.rt.empiredrop

    @staticmethod
    def sign_in(client):
        with client.session_transaction() as session:
            session.update(user='gingrsnaps', auth_version=1, csrf=fixture.CSRF)

    def publish_race(self):
        payload = result()
        payload['race']['is_active'] = True
        settings = self.draft(prize_pool_usd='2000.00', prize_rewards_usd=rewards())
        published = self.publish(self.validated(settings, payload))
        self.assertEqual(published.status_code, 200, published.text)

    def history(self):
        return self.client.get('/admin/empiredrop/status').json['history']

    def retrieve(self, payload, link=CURRENT_RACE_URL):
        with patch.object(self.board, '_request', return_value=payload) as request:
            response = self.post(LOOKUP, dict(race_link=link))
            request.assert_called_once_with(API_ROOT + '/' + link.split('/')[-1])
            return response

    def test_ended_while_published_no_replacement_or_visitor_write_required(self):
        self.publish_race()
        before = self.persisted()
        self.now = END - 1
        self.assertEqual(self.history(), [])
        self.assertEqual(self.public.get(FEED).json['races'], [])
        self.assertIn('No completed EmpireDrop results', self.public.get(PAGE).text)
        self.now = END
        self.assertEqual(self.rt.store.empire_history(raw=True), [])
        history = self.history()
        self.assertEqual(len(history), 1)
        item = history[0]
        self.assertTrue(item['completed'] and item['public_ready'])
        self.assertEqual([r['provider_id'] for r in item['rows'][:2]], ['000003142', 'A_bC-02'])
        self.assertEqual(item['provider_number'], 42)
        page = self.client.get('/admin?tab=empiredrop').text.split('id="empireHistoryList"')[1]
        self.assertIn('<code data-empire-provider-id>000003142</code>', page)
        self.assertIn('<code data-empire-provider-id>A_bC-02</code>', page)
        self.assertIn(CURRENT_RACE_SLUG, page)
        feed = self.public.get(FEED).json
        self.assertEqual(feed['selected']['id'], item['id'])
        self.assertEqual(feed['selected']['end_time'], END)
        self.assertEqual(feed['selected']['source_url'], CURRENT_RACE_URL)
        self.assertEqual(feed['selected']['prize_pool'], '$2,000.00')
        self.assertEqual(feed['selected']['rows'][0]['prize'], '$1,000.00')
        self.assertIn('before the race ended', self.public.get(PAGE).text)
        self.assertEqual(self.persisted(), before)

    def test_no_ids_or_unmasked_names_in_any_public_response_or_fragment(self):
        self.publish_race()
        self.now = END + 1
        for url in (PAGE, FEED, FEED+'&panel_version=old', FEED+'&race='+CURRENT_RACE_SLUG,
                    '/history', '/history-state', '/public-state', '/?provider=empiredrop'):
            with self.subTest(url=url):
                view = self.public.get(url)
                self.assertEqual(view.status_code, 200)
                for value in ('000003142', 'A_bC-02', 'never-the-player-id', 'Same player name',
                              'provider_id', 'source_signature', 'hash_id', 'synthetic-id-'):
                    self.assertNotIn(value, view.text)
        page = self.public.get(PAGE).text
        self.assertIn('Sa******', page)
        self.assertIn('href="/?provider=empiredrop#leaderboard"', page)
        self.assertIn('href="/history?provider=empiredrop"', self.public.get('/history').text)
        self.assertIn('id="historyNav" href="/history?provider=empiredrop"', self.public.get('/?provider=empiredrop').text)
        version = re.search(r'id="empireHistoryResults" data-version="([a-f0-9]+)"', page)[1]
        self.assertIsNone(self.public.get(FEED+'&panel_version='+version).json['panel'])
        self.assertIn('Sa******', self.public.get(FEED+'&panel_version=outdated').json['panel'])
        self.assertIn('weeks', self.public.get('/history-state').json)

    def test_restart_and_recovery_rebuild_history_from_finished_live_snapshot(self):
        self.publish_race()
        self.now = END + 12
        destination = self.root / 'new-server'
        recovery = Config(destination).recovery
        recovery.parent.mkdir(parents=True, exist_ok=True)
        recovery.write_bytes(self.client.get('/admin/recovery-backup').data)
        for root in [self.root, destination]:
            restored = create_app(root, testing=True)
            self.addCleanup(restored.extensions['runtime'].store.close)
            client = restored.test_client()
            self.assertEqual(client.get(FEED).json['selected']['count'], 8)
            self.sign_in(client)
            self.assertEqual(client.get('/admin/empiredrop/status').json['history'][0]['rows'][0]['provider_id'], '000003142')

    def test_closed_empty_and_failed_refresh_keep_confirmed_players(self):
        self.publish_race()
        self.now = END + 1
        before = self.history()[0]
        for active in [True, False]:
            reply = result()
            reply['race']['is_active'] = active
            reply['ranking'] = []
            with patch.object(self.board, '_request', return_value=reply):
                self.board.check()
            self.assertEqual(self.history()[0]['rows'], before['rows'])
            self.assertEqual(self.history()[0]['updated_at'], before['updated_at'])
            self.assertEqual(len(self.rt.store.empire_history(raw=True)), 1)
            self.now += 301
        with patch.object(self.board, '_request', side_effect=ProviderError('Offline', kind='connection')):
            self.board.check()
        self.assertEqual(self.history()[0]['rows'], before['rows'])
        self.assertEqual(self.public.get(FEED).json['selected']['count'], 8)

    def test_closed_empty_republication_cannot_discard_saved_history(self):
        self.publish_race()
        self.now = END + 100
        before = self.persisted()
        payload = result()
        payload['ranking'] = []
        self.assertEqual(self.publish(self.validated(reply=payload)).status_code, 422)
        self.assertEqual(self.persisted(), before)
        self.assertEqual(self.history()[0]['rows'][0]['provider_id'], '000003142')

    def test_worker_records_one_durable_archive_and_same_race_rechecks_update_it(self):
        self.publish_race()
        self.now = END + 300
        for total in [127030, 131040]:
            payload = result()
            payload['ranking'][0]['total'] = total
            with patch.object(self.board, '_request', return_value=payload):
                self.board.check()
            self.assertEqual(len(self.rt.store.empire_history(raw=True)), 1)
            self.assertEqual(len(self.history()), 1)
            self.assertEqual(self.public.get(FEED).json['selected']['rows'][0]['wager'], f'${total/100:,.2f}')
            self.now += 301
        archived = self.client.get('/admin/recovery-backup').json['empiredrop_history']
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0]['snapshot']['rows'][0]['provider_id'], '000003142')

    def test_replaced_early_private_until_cutoff_deduped_after_replacement(self):
        self.publish_race()
        self.now += 1
        replacement = result('another-period')
        replacement['race']['end_date'] = '2026-12-31T23:59:59Z'
        review = self.validated(self.draft(race_link='another-period', end_et='2026-12-31T19:00'), replacement)
        self.assertEqual(self.publish(review).status_code, 200)
        self.assertFalse(self.history()[0]['completed'])
        self.assertEqual(self.public.get(FEED).json['races'], [])
        self.now = END
        self.assertEqual(len(self.history()), 1)
        self.assertEqual(self.public.get(FEED).json['selected']['race_slug'], CURRENT_RACE_SLUG)
        self.assertEqual(self.public.get(FEED).json['selected']['rows'][0]['prize'], '$1,000.00')
        self.assertEqual(self.board.public()['provider_race']['race_slug'], 'another-period')

    def test_official_link_retrieval_is_cached_and_independent_of_both_live_boards(self):
        self.now = END + 20
        before = (self.rt.store.admin(), self.rt.store.live('shuffle'), self.rt.store.live('empiredrop'),
                  copy.deepcopy(self.board.observed_race))
        response = self.retrieve(result())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json['count'], 8)
        self.assertEqual(response.json['history'][0]['rows'][1]['provider_id'], 'A_bC-02')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertNotIn('never-the-player-id', response.text)
        saved = self.persisted()
        with patch.object(self.board, '_request', side_effect=AssertionError('Cache must be reused')):
            self.assertEqual(self.post(LOOKUP, {'race_link':CURRENT_RACE_SLUG}).status_code, 200)
        self.assertEqual(self.persisted(), saved)
        self.assertEqual((self.rt.store.admin(), self.rt.store.live('shuffle'), self.rt.store.live('empiredrop'),
                          self.board.observed_race), before)
        self.assertEqual(len(self.rt.store.empire_history(raw=True)), 1)
        self.assertEqual(self.public.get(FEED).json['selected']['prize_pool'], '$2,000.00')
        self.assertNotIn('before the race ended', self.public.get(PAGE).text)

    def test_unavailable_ids_and_backfill_are_never_joined_by_display_name(self):
        self.publish_race()
        self.now = END + 1
        with self.rt.store.connection(transaction=True) as conn:
            for row in conn['live']['empiredrop']['rows']:
                row.pop('provider_id')
        self.assertEqual(self.history()[0]['rows'][0]['provider_id'], '')
        self.assertIn('ID not available', self.client.get('/admin?tab=empiredrop').text.split('id="empireHistoryList"')[1])
        payload = result()
        payload['ranking'][0]['rank'], payload['ranking'][1]['rank'] = 2, 1
        response = self.retrieve(payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(self.history()), 1)
        self.assertEqual(self.history()[0]['rows'][0]['provider_id'], 'A_bC-02')
        self.assertEqual(self.public.get(FEED).json['selected']['rows'][0]['prize'], '$1,000.00')
        self.assertNotIn('provider_id', self.rt.store.live('empiredrop')['rows'][0])

    def test_two_races_with_same_dates_do_not_share_ids_or_prizes(self):
        self.now = END + 10
        self.assertEqual(self.retrieve(result()).status_code, 200)
        self.now += 1
        other = result('other-race')
        other['ranking'][0]['user']['hash_id'] = 'different-id'
        other['ranking'][0]['total'] = 90572
        self.assertEqual(self.retrieve(other, 'other-race').status_code, 200)
        self.assertEqual(len(self.history()), 2)
        latest = self.public.get(FEED).json
        self.assertEqual(latest['selected']['prize_pool'], 'Not announced')
        self.assertEqual(latest['selected']['rows'][0]['wager'], '$905.72')
        self.assertEqual(self.history()[0]['rows'][0]['provider_id'], 'different-id')
        key = latest['races'][1]['id']
        self.assertEqual(self.public.get(FEED+'&race='+key).json['selected']['prize_pool'], '$2,000.00')
        missing = self.public.get(FEED+'&race=no-such-race').json
        self.assertTrue(missing['missing'])
        self.assertIsNone(missing['selected'])

    def test_lookup_refuses_unfinished_mismatched_or_unusable_provider_results(self):
        self.publish_race()
        before = self.persisted()
        self.now = END - 1
        self.assertEqual(self.retrieve(result()).status_code, 422)
        self.now = END + 1
        for bad in ['wrong-identifier', 'empty', 'missing-id', 'partial', 'wrong-type']:
            with self.subTest(bad=bad):
                payload = result()
                if bad == 'wrong-identifier':
                    payload['race']['slug'] = 'unrelated'
                if bad == 'empty':
                    payload['ranking'] = []
                if bad == 'missing-id':
                    del payload['ranking'][1]['user']['hash_id']
                if bad == 'partial':
                    payload['ranking'].pop()
                if bad == 'wrong-type':
                    payload['race']['engine'] = 'RAFFLE'
                self.assertEqual(self.retrieve(payload).status_code, 422)
                self.assertEqual(self.persisted(), before)
                self.now += 301
        with patch.object(self.board, '_request', side_effect=ProviderError('No longer available', kind='not_found')):
            self.assertEqual(self.post(LOOKUP, {'race_link':CURRENT_RACE_URL}).status_code, 422)
        self.assertEqual(self.persisted(), before)

    def test_lookup_requires_superadmin_csrf_and_official_link(self):
        data = dict(race_link=CURRENT_RACE_URL)
        with patch.object(self.board, '_request', side_effect=AssertionError('No calls allowed')):
            self.assertEqual(self.public.post(LOOKUP, json=data, headers=fixture.HEADERS).status_code, 401)
            self.assertEqual(self.client.post(LOOKUP, json=data).status_code, 400)
            for bad in ['', 'https://example.org/c/red/fake', '../escape', 22, [], 'https://empiredrop.com/c/other/test']:
                self.assertEqual(self.post(LOOKUP, {'race_link':bad}).status_code, 422)
            revision, admin = self.rt.store.admin()
            admin['users']['staff'] = copy.deepcopy(admin['users']['gingrsnaps'])
            self.rt.commit(admin, revision)
            with self.client.session_transaction() as session:
                session.update(user='staff', auth_version=1, csrf=fixture.CSRF)
            self.assertEqual(self.post(LOOKUP, data).status_code, 403)

    def test_pre_close_cached_response_cannot_be_promoted_to_final(self):
        self.now = END - 1
        self.publish_race()
        self.now = END
        with patch.object(self.board, '_request', side_effect=AssertionError('Respect provider cache')):
            response = self.post(LOOKUP, {'race_link': CURRENT_RACE_URL})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.history()[0]['updated_at'], END-1)
        self.assertEqual(self.rt.store.empire_history(raw=True), [])

    def test_concurrent_editor_save_cannot_be_overwritten_by_history(self):
        self.now = END + 60
        def save_during_lookup(url):
            rev, admin = self.rt.store.admin()
            admin['overrides']['example'] = '100.00'
            self.rt.store.save(admin, rev)
            return result()
        with patch.object(self.board, '_request', side_effect=save_during_lookup):
            response = self.post(LOOKUP, {'race_link':CURRENT_RACE_URL})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.rt.store.empire_history(raw=True), [])
        self.assertEqual(self.rt.store.admin()[1]['overrides']['example'], '100.00')
