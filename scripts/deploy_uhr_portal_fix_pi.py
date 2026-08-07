#!/usr/bin/env python3
"""Fix: /uhr was served from stale /var/www — proxy to :8080 + sync copy."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

uhr = (ROOT / "traumuhr" / "webpages" / "uhr.html").read_text(encoding="utf-8")
nginx = (ROOT / "scripts" / "nginx-traumuhr-gateway.conf").read_text(encoding="utf-8")
assert ">Hauptmenü</a>" in uhr and "← Hauptmenü" not in uhr
assert 'href="/live">Live</a>' in uhr
assert "proxy_pass http://127.0.0.1:8080/uhr" in nginx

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
with sftp.file("/tmp/uhr.html", "w") as f:
    f.write(uhr.replace("\r\n", "\n"))
with sftp.file("/tmp/nginx-traumuhr-gateway.conf", "w") as f:
    f.write(nginx.replace("\r\n", "\n"))
# also ensure repo webpages copy
with sftp.file("/tmp/uhr-repo.html", "w") as f:
    f.write(uhr.replace("\r\n", "\n"))
sftp.close()

remote = r"""
set -euo pipefail
install -m 644 -o li -g li /tmp/uhr-repo.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/uhr.html
install -m 644 /tmp/uhr.html /var/www/traumuhr/uhr.html
chown root:root /var/www/traumuhr/uhr.html 2>/dev/null || true
# nginx gateway
live=/etc/nginx/sites-available/traumuhr-gateway
install -m 644 /tmp/nginx-traumuhr-gateway.conf "$live"
nginx -t && systemctl reload nginx
sleep 0.3
echo via80=$(curl -s http://127.0.0.1/uhr | grep -oE '← Hauptmenü|>Hauptmenü</a>|>Live</a>|Aktuelles Bild der Traumuhr' | tr '\n' '|')
echo via443=$(curl -sk https://127.0.0.1/uhr | grep -oE '← Hauptmenü|>Hauptmenü</a>|>Live</a>|Aktuelles Bild der Traumuhr' | tr '\n' '|')
echo via8080=$(curl -s http://127.0.0.1:8080/uhr | grep -oE '← Hauptmenü|>Hauptmenü</a>|>Live</a>|Aktuelles Bild der Traumuhr' | tr '\n' '|')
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
