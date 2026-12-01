"""Protect the provider identity contract across the real admin HTTP flow.

Every account here is synthetic. No production API calls or account data are
used; the shared fixture rejects all outbound HTTP.
"""
import json
import unittest
from unittest.mock import patch

import test_empire_publish as fixture
from integrations import ProviderError


class EmpireUserIDHTTPTests(unittest.TestCase):
    setUp = fixture.EmpirePublishHTTPTests.setUp
    draft = fixture.EmpirePublishHTTPTests.draft
    post = fixture.EmpirePublishHTTPTests.post
    preview = fixture.EmpirePublishHTTPTests.preview
    validated = fixture.EmpirePublishHTTPTests.validated
    publish = fixture.EmpirePublishHTTPTests.publish

    def test_preview_and_publication_keep_exact_ids_for_identical_display_names(self):
        reply = fixture.provider_reply()
        for row in reply['ranking'][:2]:
            row['user']['name'] = 'Sa******'
            row['shared_data'] = {'steam_id': 'synthetic-steam-not-the-empire-id'}
        expected = [row['user']['hash_id'] for row in reply['ranking']]
        review = self.validated(reply=reply)
        self.assertEqual([row['provider_id'] for row in review['rows']], expected)
        self.assertNotIn('synthetic-steam-not-the-empire-id', json.dumps(review))

        response = self.publish(review)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([row['provider_id'] for row in response.json['state']['rows']], expected)
        for endpoint in ('/admin/empiredrop/status', '/admin/status'):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)
                self.assertEqual(response.status_code, 200)
                value = response.json['empiredrop'] if endpoint == '/admin/status' else response.json
                self.assertEqual([row['provider_id'] for row in value['rows']], expected)
                self.assertEqual(value['rows'][0]['username'], value['rows'][1]['username'])
                self.assertEqual(response.headers['Cache-Control'], 'no-store')

    def test_public_pages_keep_masked_names_and_separate_opaque_ids(self):
        self.assertEqual(self.publish(self.validated()).status_code, 200)
        anonymous = self.app.test_client()
        for endpoint in ('/public-state', '/?provider=empiredrop', '/data',
                         '/history-state', '/config', '/healthz', '/readyz'):
            with self.subTest(endpoint=endpoint):
                response = anonymous.get(endpoint)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertNotIn('synthetic-id-', response.text)
                self.assertNotIn('provider_id', response.text)
                self.assertNotIn('Player1', response.text)
        rows = anonymous.get('/public-state').json['empiredrop']['rows']
        self.assertEqual(len({row['id'] for row in rows}), len(rows))
        for row in rows:
            self.assertRegex(row['id'], r'^[a-f0-9]{16}$')
            self.assertEqual(row['username'], 'Pl******')
        self.assertNotIn('synthetic-id-', self.client.get('/admin/diagnostics').text)

    def test_logged_out_visitors_cannot_read_private_identity_endpoints(self):
        self.assertEqual(self.publish(self.validated()).status_code, 200)
        anonymous = self.app.test_client()
        responses = [anonymous.get('/admin/empiredrop/status'),
                     anonymous.get('/admin/status'),
                     anonymous.post('/admin/empiredrop/preview', json=self.draft(), headers=fixture.HEADERS)]
        for response in responses:
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertNotIn('synthetic-id-', response.text)

    def test_refresh_keeps_provider_identity_when_the_display_name_changes(self):
        self.assertEqual(self.publish(self.validated()).status_code, 200)
        before = self.client.get('/public-state').json['empiredrop']['rows'][0]['id']
        reply = fixture.provider_reply()
        reply['ranking'][0]['user']['name'] = 'Renamed player'
        self.now += 301
        with patch.object(self.rt.empiredrop, '_request', return_value=reply) as request:
            self.rt.empiredrop.check()
        request.assert_called_once()
        private = self.client.get('/admin/empiredrop/status').json
        self.assertEqual(private['rows'][0]['provider_id'], 'synthetic-id-1')
        self.assertEqual(private['rows'][0]['username'], 'Renamed player')
        public = self.client.get('/public-state').json['empiredrop']['rows'][0]
        self.assertEqual(public['id'], before)
        self.assertEqual(public['username'], 'Re******')

    def test_failed_refresh_retains_last_confirmed_ids_and_rows(self):
        self.assertEqual(self.publish(self.validated()).status_code, 200)
        before = self.client.get('/admin/empiredrop/status').json
        self.now += 301
        with patch.object(self.rt.empiredrop, '_request', side_effect=ProviderError(
                'Synthetic connection failure.', kind='network')) as request:
            self.rt.empiredrop.check()
        request.assert_called_once()
        current = self.client.get('/admin/empiredrop/status').json
        self.assertEqual(current['rows'], before['rows'])
        self.assertEqual(current['updated_at'], before['updated_at'])
        self.assertTrue(current['error'])


if __name__ == '__main__':
    unittest.main()
