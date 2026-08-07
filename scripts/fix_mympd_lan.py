#!/usr/bin/env python3
"""myMPD auf :8081 im LAN öffnen; /media/ → Redirect; Portal-Link fixen."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REPO = Path(__file__).resolve().parents[1]
REMOTE = "/home/li/Traumuhr_Raspberry"


def sh(c, cmd, timeout=60):
    _, o, _ = c.exec_command(cmd, timeout=timeout, get_pty=True)
    print(o.read().decode("utf-8", "replace")[-3000:], flush=True)


def sudo(c, cmd, timeout=60):
    b64 = base64.b64encode(cmd.encode()).decode()
    sh(
        c,
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=timeout,
    )


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    for rel, remote in (
        ("traumuhr/webpages/index.html", f"{REMOTE}/traumuhr/webpages/index.html"),
        ("scripts/nginx-traumuhr-gateway.conf", "/tmp/nginx-traumuhr-gateway.conf"),
        ("multimedia/README.md", f"{REMOTE}/multimedia/README.md"),
    ):
        data = (REPO / rel).read_bytes().replace(b"\r\n", b"\n")
        with sftp.file(remote, "wb") as f:
            f.write(data)
        print("put", remote, flush=True)
    sftp.close()

    sudo(
        c,
        r"""
set -e
# myMPD im LAN erreichbar (nicht nur 127.0.0.1)
for d in /var/lib/mympd/config /var/lib/private/mympd/config; do
  [ -d "$d" ] || continue
  printf '%s' '[::]' > "$d/http_host"
  printf '%s' '8081' > "$d/http_port"
  printf '%s' 'false' > "$d/ssl"
  printf '%s' 'http://127.0.0.1:8081' > "$d/mympd_uri"
done
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
nginx -t
systemctl reload nginx
systemctl restart mympd
sleep 1
# Portal-HTML für nginx
cp -a /home/li/Traumuhr_Raspberry/traumuhr/webpages/. /var/www/traumuhr/
chown -R root:www-data /var/www/traumuhr
chmod -R a+rX /var/www/traumuhr
ss -lntp | grep -E ':8081|:80 ' || true
curl -sf -o /dev/null -w 'mympd=%{http_code}\n' http://127.0.0.1:8081/
curl -sf -o /dev/null -w 'media_redir=%{redirect_url} code=%{http_code}\n' http://127.0.0.1/media/ || true
""",
    )
    c.close()
    print("DONE — Mediacenter: http://%s:8081/" % HOST, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
