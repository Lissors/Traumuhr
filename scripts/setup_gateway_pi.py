#!/usr/bin/env python3
"""Install nginx gateway: :80 → Portal + Traumuhr + /media/ (myMPD)."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REPO = Path(__file__).resolve().parents[1]
REMOTE = "/home/li/Traumuhr_Raspberry"


def sh(c: paramiko.SSHClient, cmd: str, timeout: int = 300) -> str:
    print(">>>", cmd[:120], flush=True)
    _, o, e = c.exec_command(cmd, timeout=timeout, get_pty=True)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        print(out[-2500:] if len(out) > 2500 else out, flush=True)
    if err.strip():
        print(err[-400:], flush=True)
    return out + err


def sudo(c: paramiko.SSHClient, cmd: str, timeout: int = 300) -> str:
    b64 = base64.b64encode(cmd.encode("utf-8")).decode("ascii")
    return sh(
        c,
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=timeout,
    )


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=20,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()

    uploads = [
        ("traumuhr/web.py", f"{REMOTE}/traumuhr/web.py"),
        ("traumuhr/webpages/index.html", f"{REMOTE}/traumuhr/webpages/index.html"),
        ("traumuhr/webpages/uhr.html", f"{REMOTE}/traumuhr/webpages/uhr.html"),
        ("scripts/traumuhr-portal-nat.sh", "/tmp/traumuhr-portal-nat.sh"),
        ("scripts/nginx-traumuhr-gateway.conf", "/tmp/nginx-traumuhr-gateway.conf"),
        ("multimedia/README.md", f"{REMOTE}/multimedia/README.md"),
    ]
    for rel, remote in uploads:
        local = REPO / rel.replace("/", os.sep)
        if not local.is_file():
            print("skip missing", local, flush=True)
            continue
        data = local.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        with sftp.file(remote, "wb") as f:
            f.write(data)
        print("put", remote, flush=True)
    sftp.close()

    sudo(
        c,
        "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
        "DEBIAN_FRONTEND=noninteractive apt-get install -y nginx grim",
        timeout=600,
    )

    sudo(
        c,
        r"""
set -e
install -m 755 /tmp/traumuhr-portal-nat.sh /usr/local/sbin/traumuhr-portal-nat
mkdir -p /var/www/traumuhr
cp -a /home/li/Traumuhr_Raspberry/traumuhr/webpages/. /var/www/traumuhr/
chown -R root:www-data /var/www/traumuhr
chmod -R a+rX /var/www/traumuhr
install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
rm -f /etc/nginx/sites-enabled/default
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway
nginx -t
systemctl enable nginx
systemctl restart nginx
/usr/local/sbin/traumuhr-portal-nat 8080 192.168.4.1 || true
# myMPD: nur System-Unit, lokal :8081 (kein User-Unit-Duplikat auf :8080)
systemctl stop mympd || true
rm -f /etc/systemd/user/default.target.wants/mympd.service
pkill -9 mympd || true
sleep 1
mympd-config -s 1 MYMPD_HTTP_PORT 8081 MYMPD_SSL false MYMPD_HTTP true MYMPD_HTTP_HOST 127.0.0.1 2>&1 || true
for d in /var/lib/mympd/config /var/lib/private/mympd/config; do
  if [ -d "$d" ]; then
    printf '8081' > "$d/http_port"
    printf 'false' > "$d/ssl"
    printf 'true' > "$d/http"
    printf '127.0.0.1' > "$d/http_host"
  fi
done
systemctl start mympd
sleep 1
systemctl is-active nginx
systemctl is-active mympd
ss -lntp | grep -E ':80|:8080|:8081' || true
""",
        timeout=120,
    )

    sh(
        c,
        """
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
# Traumuhr-Web neu laden (wenn Uhr läuft) — Hub neu starten reicht für Dateien auf Disk
systemctl --user restart traumuhr.service
sleep 2
curl -sf -o /dev/null -w 'root=%{http_code}\n' http://127.0.0.1/
curl -sf -o /dev/null -w 'uhr=%{http_code}\n' http://127.0.0.1/uhr
curl -sf -o /dev/null -w 'media=%{http_code}\n' http://127.0.0.1/media/
# Direkt :8080 Portal
curl -sf -o /dev/null -w 'backend8080=%{http_code}\n' http://127.0.0.1:8080/ || echo backend8080=skip
""",
        timeout=40,
    )
    c.close()
    print("DONE gateway", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
