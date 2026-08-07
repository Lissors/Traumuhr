#!/usr/bin/env python3
"""Deploy: Multimedia-Link immer http://:8081 (kein https auf 8081)."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
REMOTE = "/home/li/Traumuhr_Raspberry"

files = {
    "/tmp/nginx-mympd-kiosk.conf": REPO / "scripts" / "nginx-mympd-kiosk.conf",
    "/tmp/nginx-traumuhr-gateway.conf": REPO / "scripts" / "nginx-traumuhr-gateway.conf",
    f"{REMOTE}/traumuhr/webpages/index.html": REPO / "traumuhr" / "webpages" / "index.html",
}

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
for remote, local in files.items():
    data = local.read_text(encoding="utf-8").replace("\r\n", "\n")
    with sftp.file(remote, "w") as f:
        f.write(data)
    print("put", remote, flush=True)
sftp.close()

remote = r"""
set -euo pipefail
install -m 644 /tmp/nginx-mympd-kiosk.conf /etc/nginx/sites-available/mympd-kiosk
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
ln -sfn /etc/nginx/sites-available/mympd-kiosk /etc/nginx/sites-enabled/mympd-kiosk
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway
cp -a /home/li/Traumuhr_Raspberry/traumuhr/webpages/index.html /var/www/traumuhr/index.html
nginx -t
systemctl reload nginx
echo -n 'http8081='; curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8081/; echo
echo -n 'redir='; curl -s -o /dev/null -w '%{redirect_url}\n' http://127.0.0.1/media/
grep -n "http://'" /var/www/traumuhr/index.html | head -3 || grep -n '8081' /var/www/traumuhr/index.html | head -5
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(60)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(8192)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
