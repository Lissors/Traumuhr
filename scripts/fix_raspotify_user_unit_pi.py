#!/usr/bin/env python3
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

# Show why it fails
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
export PULSE_SERVER=unix:/run/user/1000/pulse/native

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user stop raspotify.service || true

echo '=== manual librespot (3s) ==='
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  PULSE_SERVER=unix:/run/user/1000/pulse/native \
  timeout 3 /usr/bin/librespot \
    --name Traumuhr \
    --backend pulseaudio \
    --device-type speaker \
    --bitrate 160 \
    --initial-volume 50 \
    --zeroconf-port 57621 \
    --onevent /var/lib/raspotify/onevent.sh \
    --cache /var/cache/raspotify \
    --system-cache /var/lib/raspotify \
    --enable-volume-normalisation \
    --verbose 2>&1 || true

# wrapper avoids systemd env quirk with quoted conf values
cat > /usr/local/bin/traum-raspotify.sh <<'EOS'
#!/bin/bash
set -euo pipefail
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
# strip quotes from conf if sourced
NAME=Traumuhr
BITRATE=160
VOL=50
ZPORT=57621
if [[ -f /etc/raspotify/conf ]]; then
  # shellcheck disable=SC1091
  set -a
  # shell-safe parse: KEY=value lines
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
  set +a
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

# cache perms for li
chown -R li:li /var/lib/raspotify /var/cache/raspotify
# onevent needs mpc in PATH; ensure executable
chmod 755 /var/lib/raspotify/onevent.sh

UNIT=/home/li/.config/systemd/user/raspotify.service
cat > "$UNIT" <<'EOF'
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
chown li:li "$UNIT"

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service
sleep 3
echo '=== status ==='
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active raspotify.service || true
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user status raspotify.service --no-pager -l | head -30 || true
echo '=== process log (stdout via systemd) ==='
# capture by running journal from system for user unit
journalctl _UID=1000 -u raspotify --user-unit=raspotify.service -n 30 --no-pager 2>&1 | tail -40 || true
journalctl --user-unit=raspotify.service -n 30 --no-pager 2>&1 | tail -40 || true
# try reading from li journal
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  journalctl --user -u raspotify -n 30 --no-pager 2>&1 | tail -40 || true
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
chan = c.get_transport().open_session()
chan.settimeout(60)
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
print("exit", chan.recv_exit_status(), flush=True)
c.close()
