#!/usr/bin/env python3
"""Wait for the actual Envoy response, beyond HTTPRoute controller status."""
import json
import sys
import time
import urllib.request

url, route = sys.argv[1:]
expected = 'v2.0.0' if route in {'green', 'canary-0-100'} else 'v1.0.0'
weighted = route in {'canary-90-10', 'canary-50-50'}
deadline = time.monotonic() + 120
seen = set()
consecutive = 0
last_error = ''
while time.monotonic() < deadline:
    try:
        versions = []
        # beta differentiates A/B from Shadow (both have v1 as the default).
        for beta in ([False, True] if route in {'ab', 'shadow'} else [False]):
            headers = {'Host': 'task-tracker.local', 'X-Demo-ID': 'route-warmup'}
            if beta:
                headers['x-user-group'] = 'beta'
            request = urllib.request.Request(url + '/api/version', headers=headers)
            with urllib.request.urlopen(request, timeout=10) as response:
                identity = json.load(response)
                version = identity['version']
            prefix = 'task-tracker-rolling-' if route == 'rolling' else f'task-tracker-{version[:2]}-'
            assert identity['pod'].startswith(prefix), identity
            want = 'v2.0.0' if beta and route == 'ab' else expected
            if weighted:
                assert version in {'v1.0.0', 'v2.0.0'}, version
            else:
                assert version == want, f'expected {want}, received {version}'
            versions.append(version)
        seen.update(versions)
        consecutive += 1
        if consecutive >= 3 and (not weighted or seen == {'v1.0.0', 'v2.0.0'}):
            print(f'ENVOY READY: {route}, versions={sorted(seen)}', flush=True)
            raise SystemExit(0)
    except Exception as error:
        consecutive = 0
        seen.clear()
        last_error = str(error)
        print(f'Ожидаем применение {route} в Envoy: {last_error}', flush=True)
    time.sleep(0.3)
raise SystemExit(f'Envoy route {route} did not converge: {last_error}')
