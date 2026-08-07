#!/usr/bin/env python3
"""Binary-search myMPD custom.js size limit."""
from __future__ import annotations
import os

import base64

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

# create a padded console.log file of N bytes
REMOTE = r"""
set -e
N=$1
python3 - <<PY
n=int("$N")
body='console.log("x");'
pad='/'+'*'+('a'*(max(0,n-len(body)-4)))+'*/'
open('/tmp/pad.js','w').write((body+pad)[:n])
PY
install -m 644 -o li -g li /tmp/pad.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/pad.js /var/lib/mympd/config/custom_js
systemctl restart mympd
sleep 1.5
echo -n "$N "; curl -s http://127.0.0.1:8081/custom.js | wc -c
"""

b64 = base64.b64encode(REMOTE.encode()).decode()


def test(n: int) -> int:
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash -s -- {n}'",
        timeout=60,
        get_pty=True,
    )
    out = o.read().decode("utf-8", "replace")
    print(out.strip(), flush=True)
    # last number is served size
    parts = [p for p in out.replace("\r", "").split() if p.isdigit()]
    return int(parts[-1]) if parts else -1


lo, hi = 3000, 9000
best = 0
# coarse then fine
for n in (3500, 4000, 4096, 4500, 5000, 6000, 8000):
    served = test(n)
    if served > 0:
        best = n

# binary search between last good and first bad
# re-run focused
good, bad = 4000, 5000
for n in (4100, 4200, 4300, 4400, 4500, 4600, 4700, 4800, 4900):
    served = test(n)
    if served > 0:
        good = n
    else:
        bad = n
        break
print("LIMIT_AROUND", good, bad)
c.close()
