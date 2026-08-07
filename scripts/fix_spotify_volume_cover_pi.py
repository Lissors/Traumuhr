#!/usr/bin/env python3
"""Louder Spotify + stop MPD (so covers can clear) on Connect play."""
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

# Louder defaults in conf
CONF=/etc/raspotify/conf
grep -q '^LIBRESPOT_INITIAL_VOLUME=' "$CONF" \
  && sed -i 's/^#\?LIBRESPOT_INITIAL_VOLUME=.*/LIBRESPOT_INITIAL_VOLUME=100/' "$CONF" \
  || echo 'LIBRESPOT_INITIAL_VOLUME=100' >> "$CONF"

cat > /usr/local/bin/traum-raspotify.sh <<'EOS'
#!/bin/bash
set -euo pipefail
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
NAME=Traumuhr
BITRATE=160
VOL=100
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
# no --enable-volume-normalisation (made tracks ~30% quieter)
# linear softvol + 100% initial
exec /usr/bin/librespot \
  --name "$NAME" \
  --backend pulseaudio \
  --device-type speaker \
  --bitrate "$BITRATE" \
  --initial-volume "$VOL" \
  --volume-ctrl linear \
  --zeroconf-port "$ZPORT" \
  --onevent /var/lib/raspotify/onevent.sh \
  --cache /var/cache/raspotify \
  --system-cache /var/lib/raspotify \
  --verbose
EOS
chmod 755 /usr/local/bin/traum-raspotify.sh

# Stop MPD (not just pause) so UI state != play → cover clear
cat > /var/lib/raspotify/onevent.sh <<'EOS'
#!/bin/bash
case "$PLAYER_EVENT" in
  session_connected|playing|sink)
    mpc --quiet stop 2>/dev/null || true
    ;;
esac
EOS
chmod 755 /var/lib/raspotify/onevent.sh
chown li:li /var/lib/raspotify/onevent.sh

# Pulse already 100%; bump a bit if softvol still low later
export XDG_RUNTIME_DIR=/run/user/1000
export PULSE_SERVER=unix:/run/user/1000/pulse/native
pactl set-sink-volume @DEFAULT_SINK@ 100% 2>/dev/null || true

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service
sleep 2
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active raspotify.service
# stop current MPD now so cover can clear immediately
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  mpc --quiet stop || true
echo OK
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
c.close()
