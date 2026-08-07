#!/usr/bin/env python3
"""Deploy Traumuhr pages with centered button text."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
WP = ROOT / "traumuhr" / "webpages"
names = ("uhr.html", "zeit.html", "live.html", "video.html", "sounds.html", "sd.html")
for n in names:
    t = (WP / n).read_text(encoding="utf-8")
    assert "text-align: center" in t, n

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
for n in names:
    with sftp.file(f"/tmp/{n}", "w") as f:
        f.write((WP / n).read_text(encoding="utf-8").replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
WP=/home/li/Traumuhr_Raspberry/traumuhr/webpages
for f in uhr.html zeit.html live.html video.html sounds.html sd.html; do
  install -m 644 -o li -g li "/tmp/$f" "$WP/$f"
done
install -m 644 /tmp/uhr.html /var/www/traumuhr/uhr.html
echo uhr=$(curl -s http://127.0.0.1:8080/uhr | grep -c 'text-align: center')
echo video=$(curl -s http://127.0.0.1:8080/video | grep -c 'text-align: center')
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(40)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
