#!/usr/bin/env python3
"""Switch raspotify from system service to user service (li / PipeWire)."""
from __future__ import annotations
import os

import base64
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE = r"""
set -euo pipefail

systemctl disable --now raspotify.service 2>/dev/null || true
systemctl mask raspotify.service 2>/dev/null || true
rm -rf /etc/systemd/system/raspotify.service.d 2>/dev/null || true
systemctl daemon-reload

CONF=/etc/raspotify/conf
grep -q '^LIBRESPOT_NAME=' "$CONF" \
  && sed -i 's/^#\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' "$CONF" \
  || echo 'LIBRESPOT_NAME="Traumuhr"' >> "$CONF"
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' "$CONF"
sed -i '/^LIBRESPOT_DEVICE=/d' "$CONF"
chmod 644 "$CONF"

cat > /var/lib/raspotify/onevent.sh <<'EOS'
#!/bin/bash
case "$PLAYER_EVENT" in
  session_connected|playing|sink)
    mpc --quiet pause 2>/dev/null || true
    ;;
esac
EOS
chmod 755 /var/lib/raspotify/onevent.sh
chown -R li:li /var/lib/raspotify /var/cache/raspotify

cat > /usr/local/bin/traum-raspotify.sh <<'EOS'
#!/bin/bash
set -euo pipefail
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
NAME=Traumuhr
BITRATE=160
VOL=50
ZPORT=57621
if [[ -f /etc/raspotify/conf ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    [[ -z "${line// }" ]] && continue
    case "$line" in
      LIBRESPOT_NAME=*) NAME="${line#LIBRESPOT_NAME=}"; NAME="${NAME%\"}"; NAME="${NAME#\"}" ;;
      LIBRESPOT_BITRATE=*) BITRATE="${line#LIBRESPOT_BITRATE=}"; BITRATE="${BITRATE%\"}"; BITRATE="${BITRATE#\"}" ;;
      LIBRESPOT_INITIAL_VOLUME=*) VOL="${line#LIBRESPOT_INITIAL_VOLUME=}"; VOL="${VOL%\"}"; VOL="${VOL#\"}" ;;
      LIBRESPOT_ZEROCONF_PORT=*) ZPORT="${line#LIBRESPOT_ZEROCONF_PORT=}"; ZPORT="${ZPORT%\"}"; ZPORT="${ZPORT#\"}" ;;
    esac
  done < /etc/raspotify/conf
fi
exec /usr/bin/librespot \
  --name "$NAME" \
  --backend pulseaudio \
  --device-type speaker \
  --bitrate "$BITRATE" \
  --initial-volume "$VOL" \
  --zeroconf-port "$ZPORT" \
  --onevent /var/lib/raspotify/onevent.sh \
  --cache /var/cache/raspotify \
  --system-cache /var/lib/raspotify \
  --enable-volume-normalisation \
  --verbose
EOS
chmod 755 /usr/local/bin/traum-raspotify.sh

loginctl enable-linger li
UNIT_DIR=/home/li/.config/systemd/user
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/raspotify.service" <<'EOF'
[Unit]
Description=Raspotify (user) Spotify Connect Traumuhr
After=pipewire-pulse.service pipewire.service
Wants=pipewire-pulse.service

[Service]
Type=simple
Restart=always
RestartSec=5
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
ExecStart=/usr/local/bin/traum-raspotify.sh

[Install]
WantedBy=default.target
EOF
chown -R li:li /home/li/.config/systemd

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable --now raspotify.service
sleep 2
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active raspotify.service
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user status raspotify.service --no-pager -l | head -20
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
chan = c.get_transport().open_session()
chan.settimeout(120)
chan.get_pty()
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    try:
        chunk = chan.recv(4096)
    except Exception:
        break
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
