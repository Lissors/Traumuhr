#!/usr/bin/env python3
"""Deploy Hauptmenü with portrait.png footer like Pi hub."""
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
png = (ROOT / "traumuhr" / "webpages" / "portrait.png").read_bytes()
ngx = (ROOT / "scripts" / "nginx-traumuhr-gateway.conf").read_text(encoding="utf-8")
assert 'src="/portrait.png"' in html
assert "location = /portrait.png" in ngx
assert len(png) > 1000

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
with sftp.file("/tmp/index.html", "wb") as f:
    f.write(html.replace("\r\n", "\n").encode("utf-8"))
with sftp.file("/tmp/portrait.png", "wb") as f:
    f.write(png)
with sftp.file("/tmp/nginx-traumuhr-gateway.conf", "w") as f:
    f.write(ngx.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
install -m 644 -o li -g li /tmp/index.html "$REPO/traumuhr/webpages/index.html"
install -m 644 -o li -g li /tmp/portrait.png "$REPO/traumuhr/webpages/portrait.png"
install -m 644 /tmp/index.html /var/www/traumuhr/index.html
install -m 644 /tmp/portrait.png /var/www/traumuhr/portrait.png
install -m 644 /tmp/portrait.png "$REPO/hub/assets/portrait.png"
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway
nginx -t
systemctl reload nginx
echo img=$(curl -sI http://127.0.0.1/portrait.png | tr -d '\r' | grep -iE 'HTTP/|Content-Type|Content-Length' | paste -sd '|' -)
echo html=$(grep -c 'portrait.png' /var/www/traumuhr/index.html)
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
