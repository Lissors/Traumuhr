#!/usr/bin/env python3
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
html = (ROOT / "traumuhr" / "webpages" / "sounds.html").read_text(encoding="utf-8")
assert "Pendelsound" in html
assert "Zeiteinstellung Pendeltick" in html
assert "Zeiteinstellung Tick" not in html
assert "Sekundenticktack" not in html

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
with sftp.file("/tmp/sounds.html", "w") as f:
    f.write(html.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
install -m 644 -o li -g li /tmp/sounds.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html
echo ok=$(curl -s http://127.0.0.1:8080/sounds | grep -c 'Zeiteinstellung Pendeltick')
echo old=$(curl -s http://127.0.0.1:8080/sounds | grep -c 'Zeiteinstellung Tick<' || true)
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
