#!/usr/bin/env python3
"""Deploy Hub-WLAN (:8085) + nginx + Portal/Menü-Updates."""
from __future__ import annotations
import os

import base64
import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
REMOTE = "/home/li/Traumuhr_Raspberry"

files = {
    "/tmp/hub-wifi_web.py": REPO / "hub/wifi_web.py",
    "/tmp/hub-wlan.html": REPO / "hub/webpages/wlan.html",
    "/tmp/hub-pi_kiosk.sh": REPO / "hub/pi_kiosk.sh",
    "/tmp/hub-menu.py": REPO / "hub/menu.py",
    "/tmp/traumuhr-web.py": REPO / "traumuhr/web.py",
    "/tmp/zeit.html": REPO / "traumuhr/webpages/zeit.html",
    "/tmp/index.html": REPO / "traumuhr/webpages/index.html",
    "/tmp/uhr.html": REPO / "traumuhr/webpages/uhr.html",
    "/tmp/nginx-traumuhr-gateway.conf": REPO / "scripts/nginx-traumuhr-gateway.conf",
}
assert "hub-wifi" in files["/tmp/hub-wifi_web.py"].read_text(encoding="utf-8")
assert 'text="WLAN"' in files["/tmp/hub-menu.py"].read_text(encoding="utf-8")
assert "8085" in files["/tmp/nginx-traumuhr-gateway.conf"].read_text(encoding="utf-8")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=25,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
for remote, local in files.items():
    data = local.read_text(encoding="utf-8").replace("\r\n", "\n")
    with sftp.file(remote, "w") as f:
        f.write(data)
    print("put", remote)
sftp.close()

remote = r"""
set -euo pipefail
REPO=/home/li/Traumuhr_Raspberry
PY=$REPO/hub/.venv/bin/python3
[ -x "$PY" ] || PY=/usr/bin/python3
UNIT_DIR=/home/li/.config/systemd/user
mkdir -p "$UNIT_DIR" "$REPO/hub/webpages" /var/www/traumuhr

install -m 644 -o li -g li /tmp/hub-wifi_web.py "$REPO/hub/wifi_web.py"
install -m 644 -o li -g li /tmp/hub-wlan.html "$REPO/hub/webpages/wlan.html"
install -m 755 -o li -g li /tmp/hub-pi_kiosk.sh "$REPO/hub/pi_kiosk.sh"
install -m 644 -o li -g li /tmp/hub-menu.py "$REPO/hub/menu.py"
install -m 644 -o li -g li /tmp/traumuhr-web.py "$REPO/traumuhr/web.py"
install -m 644 -o li -g li /tmp/zeit.html "$REPO/traumuhr/webpages/zeit.html"
install -m 644 -o li -g li /tmp/index.html "$REPO/traumuhr/webpages/index.html"
install -m 644 -o li -g li /tmp/uhr.html "$REPO/traumuhr/webpages/uhr.html"
rm -f "$REPO/traumuhr/webpages/wlan.html"

install -m 644 /tmp/nginx-traumuhr-gateway.conf /etc/nginx/sites-available/traumuhr-gateway
nginx -t
systemctl reload nginx

cp -a "$REPO/traumuhr/webpages/index.html" /var/www/traumuhr/
cp -a "$REPO/traumuhr/webpages/uhr.html" /var/www/traumuhr/
rm -f /var/www/traumuhr/wlan.html

cat > "$UNIT_DIR/traum-hub-wifi.service" <<EOF
[Unit]
Description=Traumuhr Hub WLAN setup web (:8085)
After=network.target

[Service]
Type=simple
WorkingDirectory=$REPO
Environment=PYTHONPATH=$REPO
Environment=HUB_WIFI_HOST=127.0.0.1
Environment=HUB_WIFI_PORT=8085
ExecStart=$PY $REPO/hub/wifi_web.py
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF
chown li:li "$UNIT_DIR/traum-hub-wifi.service"

# User-Dienste als li (nicht root-Bus)
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable traum-hub-wifi.service
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart traum-hub-wifi.service
sleep 2
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traum-hub-wifi.service

pkill -f '/hub/menu.py' 2>/dev/null || true
sleep 0.5
sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 \
  XCURSOR_THEME=traum-invisible XCURSOR_SIZE=32 \
  bash -c "nohup bash $REPO/hub/pi_kiosk.sh >>/tmp/traum_hub.log 2>&1 &"
sleep 2

echo -n 'wifi_health='; curl -s http://127.0.0.1:8085/health; echo
echo -n 'wifi_status='; curl -s http://127.0.0.1:8085/api/wifiStatus | head -c 220; echo
echo -n 'nginx_wlan='; curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1/wlan; echo
echo -n 'nginx_getStatus='; curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1/api/getStatus; echo
echo -n 'menu='; pgrep -af 'hub/menu.py' | head -1; echo
echo -n 'btn_wlan='; grep -c 'text="WLAN"' "$REPO/hub/menu.py"; echo
sudo -u li env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 grim /tmp/traum-screen.png || true
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(120)
chan.exec_command(
    f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'"
)
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"))

time.sleep(0.5)
sftp = c.open_sftp()
try:
    sftp.get(
        "/tmp/traum-screen.png",
        str(REPO / "scripts" / "_traum-screen.png"),
    )
    print("screenshot ok")
except Exception as ex:
    print("screenshot", ex)
sftp.close()
c.close()
