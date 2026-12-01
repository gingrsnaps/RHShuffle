"""Exercise the verified EmpireDrop editor over HTTP with a real JSON store.

No external HTTP requests or production account data are used. The fixture
matches the verified provider window and schema but uses invented participants.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from empiredrop import API_ROOT, CURRENT_RACE_SLUG, CURRENT_RACE_URL
from integrations import ProviderError
from wager_backend import create_app


NOW = int(datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp())
START = 1796068800
END = 1798675200
CSRF = 'test-empire-editor-csrf'
HEADERS = {'X-CSRF-Token': CSRF, 'Accept': 'application/json'}


def provider_reply(slug=CURRENT_RACE_SLUG):
    return {
        'race': {
            'slug': slug, 'name': 'Synthetic Code Red Leaderboard',
            'type': 'WAGER', 'engine': 'RANKING', 'currency': 'USD',
            'start_date': '2026-11-30T20:00:00.000000Z',
            'end_date': '2026-12-30T23:59:59.000000Z',
            'cache_duration': 300, 'ranks_limit': 10, 'is_active': True,
        },
        'ranking': [
            {'rank': rank, 'total': (9-rank)*10000+rank, 'unit': 'USD',
             'user': {'hash_id': 'synthetic-id-'+str(rank), 'name': 'Player'+str(rank)}}
            for rank in range(1, 9)
        ],
        'is_locked': False, 'prizes': [], 'winners': [], 'fairness': {},
    }


class EmpirePublishHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        environment = patch.dict(os.environ, {
            'APP_ENV': 'test', 'ADMIN_BOOTSTRAP_PASS': 'test-password-not-for-deployment',
            'EMPIREDROP_PUBLIC_KEY': 'synthetic-public-only',
            'EMPIREDROP_PRIVATE_KEY': 'synthetic-private-only',
        }, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.now = NOW
        clock = patch('time.time', side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        deny_http = patch('requests.sessions.Session.request',
                          side_effect=AssertionError('This test must not make external HTTP requests.'))
        deny_http.start()
        self.addCleanup(deny_http.stop)
        self.app = create_app(self.root, testing=True)
        self.rt = self.app.extensions['runtime']
        self.addCleanup(self.rt.store.close)
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session.update(user='gingrsnaps', auth_version=1, csrf=CSRF)

    def draft(self, **changes):
        value = dict(race_link=CURRENT_RACE_URL, mode='custom',
                     start_et='2026-11-30T15:00', end_et='2026-12-30T19:00',
                     settings_token=self.rt.empiredrop.configuration_token())
        value.update(changes)
        return value

    def post(self, route, payload):
        return self.client.post(route, json=payload, headers=HEADERS)

    def preview(self, draft=None, reply=None, route='/admin/empiredrop/preview'):
        with patch.object(self.rt.empiredrop, '_request', return_value=reply or provider_reply()):
            return self.post(route, self.draft() if draft is None else draft)

    def validated(self, draft=None, reply=None):
        response = self.preview(draft, reply)
        self.assertEqual(response.status_code, 200, response.text)
        value = response.get_json()
        self.assertTrue(value['publishable'], value)
        self.assertTrue(value['validation_token'])
        return value

    def publish(self, preview):
        return self.post('/admin/empiredrop/publish', {
            'validation_token': preview['validation_token'],
            'settings_token': preview['settings_token'],
        })

    def persisted(self):
        return self.rt.config.state_path.read_bytes()

    def published_empire(self):
        _, admin = self.rt.store.admin()
        return copy.deepcopy((admin.get('empiredrop_api'), admin.get('empiredrop_race'),
                              self.rt.store.live('empiredrop')))

    def test_preview_checks_submitted_source_and_dates_not_published_settings(self):
        slug = 'draft-only-code-red-race'
        before = self.persisted()
        draft = self.draft(race_link='https://empiredrop.com/c/red/'+slug,
                           start_et='2026-11-28T18:00', end_et='2026-12-28T18:00')
        with patch.object(self.rt.empiredrop, '_request', return_value=provider_reply(slug)) as request:
            response = self.post('/admin/empiredrop/preview', draft)
        self.assertEqual(response.status_code, 200, response.text)
        request.assert_called_once_with(API_ROOT+'/'+slug)
        value = response.get_json()
        self.assertFalse(value['publishable'])
        self.assertIsNone(value['validation_token'])
        self.assertEqual(value['provider_race']['race_slug'], slug)
        self.assertEqual(value['schedule']['start_input'], '2026-11-28T18:00')
        self.assertEqual(value['comparison']['start_delta_seconds'], 45*3600)
        self.assertEqual(value['comparison']['end_delta_seconds'], 49*3600)
        self.assertEqual(self.persisted(), before)

    def test_test_endpoint_uses_submitted_draft(self):
        slug = 'tested-draft-not-published'
        before = self.persisted()
        with patch.object(self.rt.empiredrop, '_request', return_value=provider_reply(slug)) as request:
            response = self.post('/admin/empiredrop/test', self.draft(race_link=slug))
        self.assertEqual(response.status_code, 200, response.text)
        request.assert_called_once_with(API_ROOT+'/'+slug)
        self.assertEqual(response.json['provider_race']['race_slug'], slug)
        self.assertEqual(self.persisted(), before)

    def test_successful_preview_does_not_publish_or_reset_shuffle(self):
        before = self.persisted()
        runtime_before = copy.deepcopy(self.rt.empiredrop.saved)
        value = self.validated()
        self.assertEqual(value['qualified_players'], 8)
        self.assertEqual(value['rows_limit'], 10)
        self.assertEqual(len(value['rows']), 8)
        self.assertEqual(self.persisted(), before)
        self.assertEqual(self.rt.empiredrop.saved, runtime_before)

    def test_failed_preview_preserves_saved_document(self):
        before = self.persisted()
        with patch.object(self.rt.empiredrop, '_request', side_effect=ProviderError(
                'Synthetic provider rejected access.', kind='access', status=403)):
            response = self.post('/admin/empiredrop/preview', self.draft())
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json['code'], 'access')
        self.assertEqual(self.persisted(), before)

    def test_mismatch_retains_observed_dates_for_admin_diagnosis(self):
        response = self.preview(self.draft(start_et='2026-11-28T18:00', end_et='2026-12-28T18:00'))
        self.assertEqual(response.status_code, 200, response.text)
        value = response.json
        self.assertFalse(value['comparison']['matches'])
        self.assertEqual(value['provider_race']['start_input'], '2026-11-30T15:00')
        self.assertEqual(value['provider_race']['end_input'], '2026-12-30T19:00')
        self.assertEqual(value['provider_race']['provider_end_time'], END-1)
        status = self.client.get('/admin/empiredrop/status').json
        self.assertEqual(status['observed_race']['start_time'], START)
        self.assertEqual(status['observed_race']['end_time'], END)
        self.assertEqual(status['observed_race']['race_slug'], CURRENT_RACE_SLUG)

    def test_adopt_preview_dates_then_publish_both_settings_and_eight_rows(self):
        before_shuffle = copy.deepcopy((self.rt.admin['site_settings'], self.rt.store.live('shuffle'),
                                        self.rt.admin['overrides'], self.rt.admin['shuffle_weekly']))
        first = self.preview(self.draft(start_et='2026-11-28T18:00', end_et='2026-12-28T18:00')).json
        actual = first['provider_race']
        # A second validation uses the same cached provider response with the
        # adopted dates; publishing must not spend another upstream request.
        with patch.object(self.rt.empiredrop, '_request', side_effect=AssertionError('Preview is already cached.')):
            second = self.post('/admin/empiredrop/preview', self.draft(
                start_et=actual['start_input'], end_et=actual['end_input']))
            self.assertEqual(second.status_code, 200, second.text)
            self.assertTrue(second.json['publishable'])
            published = self.publish(second.json)
        self.assertEqual(published.status_code, 200, published.text)
        state = published.json['state']
        self.assertEqual(state['configuration']['race_slug'], CURRENT_RACE_SLUG)
        self.assertEqual(state['schedule']['mode'], 'custom')
        self.assertEqual((state['schedule']['start_time'], state['schedule']['end_time']), (START, END))
        self.assertEqual(state['currency'], 'USD')
        self.assertEqual(state['source_currency'], 'USD')
        self.assertEqual(state['rows_limit'], 10)
        self.assertEqual(len(state['rows']), 8)
        self.assertEqual(state['rows'][0]['wager'], '$800.01')
        self.assertEqual(state['effective_interval'], 300)
        self.assertEqual(before_shuffle, (self.rt.admin['site_settings'], self.rt.store.live('shuffle'),
                                          self.rt.admin['overrides'], self.rt.admin['shuffle_weekly']))
        public = self.client.get('/public-state').json
        self.assertEqual(public['interval'], 90)
        self.assertEqual(public['site']['refresh_seconds'], 90)
        empire = public['empiredrop']
        self.assertEqual(empire['source_url'], CURRENT_RACE_URL)
        self.assertEqual(len(empire['rows']), 8)
        self.assertEqual(empire['rows_limit'], 10)
        self.assertEqual(empire['provider_race']['cache_duration'], 300)
        self.assertEqual(empire['schedule']['end_time'], END)
        encoded = json.dumps(empire)
        self.assertNotIn('synthetic-id-', encoded)
        self.assertNotIn('synthetic-private-only', encoded)
        self.assertNotIn('Player1', encoded)

    def test_published_source_dates_and_standings_survive_process_restart(self):
        preview = self.validated()
        response = self.publish(preview)
        self.assertEqual(response.status_code, 200, response.text)
        before = self.published_empire()
        again = create_app(self.root, testing=True)
        other = again.extensions['runtime']
        self.addCleanup(other.store.close)
        self.assertEqual(other.admin['empiredrop_race']['mode'], 'custom')
        self.assertEqual(other.empiredrop._settings()['race_slug'], CURRENT_RACE_SLUG)
        self.assertEqual(other.store.live('empiredrop'), before[2])
        public = again.test_client().get('/public-state').json['empiredrop']
        self.assertEqual(len(public['rows']), 8)
        self.assertEqual(public['schedule']['start_time'], START)
        self.assertEqual(public['schedule']['end_time'], END)
        self.assertEqual(public['source_currency'], 'USD')
        self.assertEqual(public['rows_limit'], 10)

    def test_migration_does_not_reapply_calendar_defaults_after_custom_publication(self):
        preview = self.validated()
        response = self.publish(preview)
        self.assertEqual(response.status_code, 200, response.text)
        # Even after the monthly-template cutoff passes, the selected custom
        # period remains the provider's period rather than silently reanchoring.
        self.now = int(datetime(2026, 12, 29, 12, tzinfo=timezone.utc).timestamp())
        again = create_app(self.root, testing=True)
        rt = again.extensions['runtime']
        self.addCleanup(rt.store.close)
        self.assertEqual(rt.admin['empiredrop_race'], {'mode': 'custom', 'start_time': START, 'end_time': END})
        self.assertEqual(rt.empiredrop._settings()['race_slug'], CURRENT_RACE_SLUG)
        self.assertEqual(len(rt.empiredrop.public()['rows']), 8)

    def test_unknown_or_unpublishable_validation_cannot_change_settings(self):
        before = self.persisted()
        mismatch = self.preview(self.draft(start_et='2026-11-28T18:00', end_et='2026-12-28T18:00')).json
        self.assertIsNone(mismatch['validation_token'])
        for validation_token in ('made-up-review', None):
            with self.subTest(token=validation_token):
                response = self.post('/admin/empiredrop/publish', {
                    'validation_token': validation_token,
                    'settings_token': self.rt.empiredrop.configuration_token(),
                })
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json['code'], 'conflict')
                self.assertEqual(self.persisted(), before)

    def test_expired_validation_cannot_publish(self):
        preview = self.validated()
        before = self.persisted()
        self.now += 301
        response = self.publish(preview)
        self.assertEqual(response.status_code, 409)
        self.assertIn('expired', response.json['error'].lower())
        self.assertEqual(self.persisted(), before)

    def test_validation_cannot_be_replayed_after_success(self):
        preview = self.validated()
        first = self.publish(preview)
        self.assertEqual(first.status_code, 200, first.text)
        before = self.persisted()
        response = self.publish(preview)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.persisted(), before)

    def test_published_source_change_invalidates_review(self):
        preview = self.validated()
        candidate = copy.deepcopy(self.rt.admin)
        candidate['empiredrop_api']['race_slug'] = 'newly-selected-other-race'
        self.rt.commit(candidate, self.rt.revision)
        before = self.persisted()
        response = self.publish(preview)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.persisted(), before)

    def test_published_calendar_change_invalidates_review(self):
        preview = self.validated()
        candidate = copy.deepcopy(self.rt.admin)
        candidate['empiredrop_race'] = {'mode': 'monthly', 'day': 28, 'hour': 18}
        self.rt.commit(candidate, self.rt.revision)
        before = self.persisted()
        response = self.publish(preview)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.persisted(), before)

    def test_credential_change_invalidates_review_without_publishing(self):
        preview = self.validated()
        before = self.persisted()
        with self.rt.config.credential_lock:
            self.rt.config.credentials['empiredrop_private_key'] = 'changed-synthetic-private'
        response = self.publish(preview)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.persisted(), before)

    def test_validation_belongs_to_the_admin_who_reviewed_it(self):
        preview = self.validated()
        candidate = copy.deepcopy(self.rt.admin)
        candidate['users']['OtherOwner'] = copy.deepcopy(candidate['users']['gingrsnaps'])
        candidate['superadmin'] = 'OtherOwner'
        self.rt.commit(candidate, self.rt.revision)
        before = self.persisted()
        other_client = self.app.test_client()
        with other_client.session_transaction() as session:
            session.update(user='OtherOwner', auth_version=1, csrf=CSRF)
        response = other_client.post('/admin/empiredrop/publish', json={
            'validation_token': preview['validation_token'],
            'settings_token': preview['settings_token'],
        }, headers=HEADERS)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn('belongs', response.json['error'])
        self.assertEqual(self.persisted(), before)

    def test_publish_uses_reviewed_values_not_unvalidated_extra_form_fields(self):
        preview = self.validated()
        response = self.post('/admin/empiredrop/publish', {
            'validation_token': preview['validation_token'],
            'settings_token': preview['settings_token'],
            'race_link': 'different-unverified-race', 'mode': 'custom',
            'start_et': '2026-12-02T01:00', 'end_et': '2027-01-02T01:00',
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json['state']['configuration']['race_slug'], CURRENT_RACE_SLUG)
        self.assertEqual(response.json['state']['schedule']['start_time'], START)
        self.assertEqual(response.json['state']['schedule']['end_time'], END)

    def test_concurrent_store_write_cannot_leave_source_and_snapshot_half_published(self):
        preview = self.validated(self.draft(race_link='draft-to-publish'), provider_reply('draft-to-publish'))
        before = self.published_empire()
        original_commit = self.rt.commit
        def race_with_another_save(candidate, revision, **kwargs):
            current_revision, current = self.rt.store.admin()
            current['site_settings']['community_name'] = 'Concurrent edit retained'
            self.rt.store.save(current, current_revision)
            return original_commit(candidate, revision, **kwargs)
        with patch.object(self.rt, 'commit', side_effect=race_with_another_save):
            response = self.publish(preview)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.published_empire(), before)
        self.assertEqual(self.rt.store.admin()[1]['site_settings']['community_name'], 'Concurrent edit retained')

    def test_provider_failure_after_publication_keeps_confirmed_standings(self):
        response = self.publish(self.validated())
        self.assertEqual(response.status_code, 200, response.text)
        before = copy.deepcopy(self.rt.empiredrop.saved)
        self.now += 300
        with patch.object(self.rt.empiredrop, '_request', side_effect=ProviderError('Synthetic timeout', kind='timeout')):
            self.rt.empiredrop.check()
        public = self.client.get('/public-state').json['empiredrop']
        self.assertEqual(len(public['rows']), 8)
        self.assertEqual(public['rows'][0]['wager'], before['rows'][0]['wager'])
        self.assertEqual(public['updated_at'], before['updated_at'])
        self.assertEqual(self.rt.empiredrop.saved['error_kind'], 'timeout')

    def test_old_separate_source_and_schedule_posts_leave_state_unchanged(self):
        before = self.persisted()
        for route, payload in (
            ('/admin/empiredrop/config', {'race_slug': 'unverified-new-race'}),
            ('/admin/empiredrop/schedule', {'mode': 'custom', 'start_et': '2026-12-02T18:00', 'end_et': '2027-01-02T18:00'}),
        ):
            with self.subTest(route=route):
                response = self.post(route, payload)
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json['code'], 'editor_updated')
                self.assertEqual(self.persisted(), before)

    def test_official_full_race_url_normalizes_to_slug(self):
        for link in (CURRENT_RACE_SLUG, CURRENT_RACE_URL, CURRENT_RACE_URL+'/', CURRENT_RACE_URL+'?utm_source=test'):
            with self.subTest(link=link):
                preview = self.preview(self.draft(race_link=link))
                self.assertEqual(preview.status_code, 200, preview.text)
                self.assertEqual(preview.json['provider_race']['race_slug'], CURRENT_RACE_SLUG)

    def test_unofficial_or_wrong_referral_url_is_rejected_before_http(self):
        invalid = [
            'http://empiredrop.com/c/red/'+CURRENT_RACE_SLUG,
            'https://empiredrop.com.evil.test/c/red/'+CURRENT_RACE_SLUG,
            'https://evil.test/c/red/'+CURRENT_RACE_SLUG,
            'https://empiredrop.com@evil.test/c/red/'+CURRENT_RACE_SLUG,
            'https://empiredrop.com/c/other/'+CURRENT_RACE_SLUG,
        ]
        before = self.persisted()
        with patch.object(self.rt.empiredrop, '_request') as request:
            for link in invalid:
                with self.subTest(link=link):
                    response = self.post('/admin/empiredrop/preview', self.draft(race_link=link))
                    self.assertEqual(response.status_code, 422)
        request.assert_not_called()
        self.assertEqual(self.persisted(), before)

    def test_native_usd_preview_and_publish_do_not_contact_exchange_service(self):
        with patch.object(self.rt.empiredrop, '_usd_rate', side_effect=AssertionError('Native USD needs no FX.')):
            preview = self.validated()
            response = self.publish(preview)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(preview['rows'][0]['wager'], '$800.01')
        self.assertEqual(response.json['state']['source_currency'], 'USD')

    def test_stale_draft_token_rejected_before_provider_request(self):
        before = self.persisted()
        with patch.object(self.rt.empiredrop, '_request') as request:
            response = self.post('/admin/empiredrop/preview', self.draft(settings_token='old-settings-token'))
        self.assertEqual(response.status_code, 409)
        request.assert_not_called()
        self.assertEqual(self.persisted(), before)

    def test_missing_csrf_and_unsigned_session_cannot_preview(self):
        before = self.persisted()
        with patch.object(self.rt.empiredrop, '_request') as request:
            response = self.client.post('/admin/empiredrop/preview', json=self.draft())
            self.assertEqual(response.status_code, 400)
            anonymous = self.app.test_client().post('/admin/empiredrop/preview', json=self.draft(), headers=HEADERS)
            self.assertEqual(anonymous.status_code, 401)
        request.assert_not_called()
        self.assertEqual(self.persisted(), before)


if __name__ == '__main__':
    unittest.main()
