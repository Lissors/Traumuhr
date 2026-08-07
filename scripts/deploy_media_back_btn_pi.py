#!/usr/bin/env python3
"""Deploy: ← Menü in traum-cover.js + schlankes custom.js (Größenlimit)."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

js_custom = (ROOT / "multimedia" / "mympd-custom.js").read_text(encoding="utf-8")
js_cover = (ROOT / "multimedia" / "traum-cover.js").read_text(encoding="utf-8")
assert "traumHubBack" in js_cover
assert "v=22" in js_custom
assert "traumHubBack" not in js_custom
assert len(js_custom.encode("utf-8")) < 7800, len(js_custom.encode("utf-8"))

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
with sftp.file("/tmp/mympd-custom.js", "w") as f:
    f.write(js_custom.replace("\r\n", "\n"))
with sftp.file("/tmp/traum-cover.js", "w") as f:
    f.write(js_cover.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
MM=/home/li/Traumuhr_Raspberry/multimedia
install -m 644 -o li -g li /tmp/traum-cover.js "$MM/traum-cover.js"
ln -sfn "$MM/traum-cover.js" "$MM/now/traum-cover.js"
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
cp -a /tmp/mympd-custom.js "$MM/mympd-custom.js"
systemctl restart mympd
sleep 1.2
echo -n custom_len=; curl -s http://127.0.0.1:8081/custom.js | wc -c; echo
echo -n loader=; curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1; echo
echo -n cover_back=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=22' | grep -c 'location.replace'; echo
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(60)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
