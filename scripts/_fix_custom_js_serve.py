#!/usr/bin/env python3
from __future__ import annotations
import os

import base64
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE = r"""
set -e
printf '%s\n' 'console.log("traum-custom-ok");' > /tmp/min.js
install -m 644 -o li -g li /tmp/min.js /var/lib/mympd/config/custom.js
install -m 644 -o li -g li /tmp/min.js /var/lib/mympd/config/custom_js
systemctl restart mympd
sleep 2
systemctl is-active mympd
echo -n 'js_headers '
curl -sI http://127.0.0.1:8081/custom.js | tr '\n' '|'
echo
echo -n 'js_body '
curl -s http://127.0.0.1:8081/custom.js
echo
echo -n 'js_len '; curl -s http://127.0.0.1:8081/custom.js | wc -c
echo -n 'css_len '; curl -s http://127.0.0.1:8081/custom.css | wc -c
ls -la /var/lib/mympd/config/custom.js /var/lib/mympd/config/custom_js
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
chan = c.get_transport().open_session()
chan.settimeout(120)
chan.get_pty()
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    try:
        chunk = chan.recv(4096)
    except Exception:
        break
    if not chunk:
        break
    out += chunk
    if b"css_len" in out and out.count(b"\n") >= 8:
        # allow a bit more
        pass
print(out.decode("utf-8", "replace"), flush=True)
c.close()
