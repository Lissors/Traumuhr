#!/usr/bin/env python3
"""Deploy Traumuhr portal index.html to Pi."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
html = (ROOT / "traumuhr" / "webpages" / "index.html").read_text(encoding="utf-8")
assert 'src="/portrait.png"' in html
assert "margin-top: auto" not in html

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
with sftp.file("/tmp/index.html", "w") as f:
    f.write(html.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/index.html "$REPO/traumuhr/webpages/index.html"
install -m 644 /tmp/index.html /var/www/traumuhr/index.html
# PNG falls noch fehlt
if [ ! -f /var/www/traumuhr/portrait.png ]; then
  install -m 644 "$REPO/traumuhr/webpages/portrait.png" /var/www/traumuhr/portrait.png \
    || install -m 644 "$REPO/hub/assets/portrait.png" /var/www/traumuhr/portrait.png
fi
echo ok=$(grep -c 'portrait.png' /var/www/traumuhr/index.html)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(30)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
