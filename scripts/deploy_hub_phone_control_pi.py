#!/usr/bin/env python3
"""Deploy: Handy-Menü steuert Pi-Hub (launcher + HTML + nginx + hub)."""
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


def main() -> int:
    files = {
        f"{REMOTE}/hub/hub_launcher.py": REPO / "hub" / "hub_launcher.py",
        f"{REMOTE}/hub/menu.py": REPO / "hub" / "menu.py",
        f"{REMOTE}/traumuhr/webpages/index.html": REPO / "traumuhr" / "webpages" / "index.html",
        f"{REMOTE}/traumuhr/webpages/uhr.html": REPO / "traumuhr" / "webpages" / "uhr.html",
        "/tmp/nginx-traumuhr-gateway.conf": REPO / "scripts" / "nginx-traumuhr-gateway.conf",
    }
    for p in files.values():
        assert p.is_file(), p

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
    for remote, local in files.items():
        data = local.read_text(encoding="utf-8").replace("\r\n", "\n")
        with sftp.file(remote, "w") as f:
            f.write(data)
        print("put", remote, flush=True)
    sftp.close()

    remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
PY="$REPO/hub/.venv/bin/python3"
[ -x "$PY" ] || PY=/usr/bin/python3

mkdir -p /var/www/traumuhr
cp -a "$REPO/traumuhr/webpages/index.html" /var/www/traumuhr/
cp -a "$REPO/traumuhr/webpages/uhr.html" /var/www/traumuhr/
rm -f /var/www/traumuhr/uebersetzer.html
chown -R root:www-data /var/www/traumuhr
chmod -R a+rX /var/www/traumuhr

install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
ln -sfn /etc/nginx/sites-available/traumuhr-gateway /etc/nginx/sites-enabled/traumuhr-gateway
nginx -t
systemctl reload nginx

UNIT_DIR=/home/li/.config/systemd/user
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/traum-hub-launcher.service" <<EOF
[Unit]
Description=Traumuhr Hub launcher (phone menu control)
After=network.target

[Service]
Type=simple
WorkingDirectory=$REPO/hub
Environment=HUB_LAUNCHER_PORT=8083
Environment=TRAUM_LAUNCH_TARGET=/run/user/1000/traum-launch-target
ExecStart=$PY $REPO/hub/hub_launcher.py
Restart=always
RestartSec=2

[Install]
WantedBy=default.target
EOF
chown -R li:li "$UNIT_DIR" "$REPO/hub/hub_launcher.py" "$REPO/hub/menu.py"
chmod 755 "$REPO/hub/hub_launcher.py"

# Alte Unit abschalten
rm -f "$UNIT_DIR/traum-ueb-launcher.service"
rm -f "$UNIT_DIR/default.target.wants/traum-ueb-launcher.service"

loginctl enable-linger li 2>/dev/null || true
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user disable --now traum-ueb-launcher.service 2>/dev/null || true
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable --now traum-hub-launcher.service
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-hub-launcher.service

rm -f /run/user/1000/traum-launch-uebersetzer /run/user/1000/traum-launch-target
pkill -f 'hub/menu.py' || true
pkill -f 'Traumuhr_Raspberry/uebersetzer/main.py' || true
pkill -f '[-]m traumuhr' || true
sleep 0.8
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traumuhr.service 2>/dev/null || true

sleep 2
echo -n 'launcher='; sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traum-hub-launcher.service || true; echo
echo -n 'traumuhr_svc='; sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traumuhr.service || true; echo
curl -sS --max-time 2 -X POST http://127.0.0.1/hub-boot/goto \
  -H 'Content-Type: application/json' -d '{"app":"menu"}' >/dev/null || true
sleep 1
echo -n 'goto_traum='; curl -sS --max-time 2 -X POST http://127.0.0.1/hub-boot/goto \
  -H 'Content-Type: application/json' -d '{"app":"traumuhr"}' || echo fail; echo
sleep 4
echo -n 'status_traum='; curl -sS --max-time 2 http://127.0.0.1/hub-boot/status || echo fail; echo
echo -n 'goto_menu='; curl -sS --max-time 2 -X POST http://127.0.0.1/hub-boot/goto \
  -H 'Content-Type: application/json' -d '{"app":"menu"}' || echo fail; echo
sleep 2
echo -n 'status_menu='; curl -sS --max-time 2 http://127.0.0.1/hub-boot/status || echo fail; echo
echo -n 'page='; curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1/ || true
pgrep -af 'hub_launcher|hub/menu|[-]m traumuhr' | grep -v pgrep || true
echo DONE
"""
    b64 = base64.b64encode(remote.encode()).decode()
    chan = c.get_transport().open_session()
    chan.get_pty()
    chan.settimeout(120)
    chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
    out = b""
    while True:
        chunk = chan.recv(8192)
        if not chunk:
            break
        out += chunk
        sys.stdout.write(chunk.decode("utf-8", "replace"))
        sys.stdout.flush()
    c.close()
    return 0 if chan.recv_exit_status() == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
