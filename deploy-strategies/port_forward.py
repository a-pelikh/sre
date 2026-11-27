#!/usr/bin/env python3
"""Drain kubectl's per-connection output to disk, retaining startup/errors on screen."""
import signal
import subprocess
import sys

profile, service, log = sys.argv[1:]


def stop(_signum, _frame):
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)
process = subprocess.Popen([
    'kubectl', '--context', profile, '-n', 'envoy-gateway-system',
    'port-forward', 'svc/' + service, '18888:80',
], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
try:
    with open(log, 'w') as output:
        for line in process.stdout:
            output.write(line)
            output.flush()
            if not line.startswith('Handling connection for '):
                print(line, end='', flush=True)
    code = process.wait()
except KeyboardInterrupt:
    code = 130
finally:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
raise SystemExit(code)
