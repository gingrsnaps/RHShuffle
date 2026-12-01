"""Repeatable local request benchmark; synthetic providers and temporary storage.

Run: python tests/benchmark_http.py
This measures Flask request/render cost, not host/network latency or capacity.
"""
import json
import statistics
import time
from unittest.mock import patch

import serve_ui_fixture as fixture


def main():
    client = fixture.app.test_client()
    with client.session_transaction() as session:
        session.update(user='gingrsnaps', auth_version=1, csrf='synthetic-benchmark')
    results = {}
    paths = ['/', '/?provider=empiredrop', '/public-state', '/history',
             '/admin?tab=overview', '/admin?tab=empiredrop', '/admin/empiredrop/status']
    with patch('requests.sessions.Session.request', side_effect=AssertionError('No network is allowed in this benchmark')):
        for path in paths:
            for _ in range(5):
                assert client.get(path).status_code == 200
            timings = []
            for _ in range(100):
                began = time.perf_counter()
                response = client.get(path)
                timings.append((time.perf_counter() - began) * 1000)
                assert response.status_code == 200
            ordered = sorted(timings)
            results[path] = dict(samples=100, p50_ms=round(statistics.median(timings), 3),
                                 p95_ms=round(ordered[94], 3), max_ms=round(ordered[-1], 3),
                                 response_bytes=len(response.data))
        public = client.get('/public-state')
        conditional = client.get('/public-state', headers={'If-None-Match': public.headers['ETag']})
        assert conditional.status_code == 304 and not conditional.data
    print(json.dumps(dict(release='2026.12.01-uniform-interface',
        method='Flask test client; 5 warmups and 100 measured requests per route; synthetic rows; no outbound HTTP',
        limitation='Local request processing only. This is not a production latency, concurrency, or provider availability test.',
        provider_http_calls_during_measurement=0, conditional_public_status=304, results=results), indent=2))
    fixture.rt.store.close()


if __name__ == '__main__':
    main()
