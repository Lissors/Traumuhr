#!/usr/bin/env python3
"""
Wire myMPD (+/-) and Spotify Connect volume to the same Pulse sink.
librespot outputs fixed full-scale; loudness = Pulse 0..200%.
"""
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

# Map MPD/myMPD 0–100% → Pulse 0–200% (100% myMPD ≈ +12 dB)
cat > /usr/local/bin/traum-volume-apply.sh <<'EOS'
#!/bin/bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"
v=$(mpc volume 2>/dev/null | sed -n 's/.*volume: *\([0-9][0-9]*\).*/\1/p' | head -1)
[[ -z "$v" ]] && exit 0
[[ "$v" -gt 100 ]] && v=100
pct=$(( v * 200 / 100 ))
pactl set-sink-volume @DEFAULT_SINK@ "${pct}%" 2>/dev/null || true
pactl set-sink-mute @DEFAULT_SINK@ 0 2>/dev/null || true
EOS
chmod 755 /usr/local/bin/traum-volume-apply.sh

cat > /usr/local/bin/traum-volume-sync.sh <<'EOS'
#!/bin/bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"
/usr/local/bin/traum-volume-apply.sh
while mpc idle mixer >/dev/null 2>&1; do
  /usr/local/bin/traum-volume-apply.sh
done
EOS
chmod 755 /usr/local/bin/traum-volume-sync.sh

# Spotify volume → mpc volume (same path as myMPD +/-)
cat > /var/lib/raspotify/onevent.sh <<'EOS'
#!/bin/bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"
case "$PLAYER_EVENT" in
  session_connected|playing|sink)
    mpc --quiet stop 2>/dev/null || true
    ;;
  volume_changed)
    if [[ -n "${VOLUME:-}" ]]; then
      pct=$(( VOLUME * 100 / 65535 ))
      [[ "$pct" -gt 100 ]] && pct=100
      mpc --quiet volume "$pct" 2>/dev/null || true
      /usr/local/bin/traum-volume-apply.sh
    fi
    ;;
esac
EOS
chmod 755 /var/lib/raspotify/onevent.sh
chown li:li /var/lib/raspotify/onevent.sh

# librespot: full digital level; volume only via Pulse (myMPD + Spotify → mpc)
cat > /usr/local/bin/traum-raspotify.sh <<'EOS'
#!/bin/bash
set -euo pipefail
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
NAME=Traumuhr
BITRATE=160
ZPORT=57621
if [[ -f /etc/raspotify/conf ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    [[ -z "${line// }" ]] && continue
    case "$line" in
      LIBRESPOT_NAME=*) NAME="${line#LIBRESPOT_NAME=}"; NAME="${NAME%\"}"; NAME="${NAME#\"}" ;;
      LIBRESPOT_BITRATE=*) BITRATE="${line#LIBRESPOT_BITRATE=}"; BITRATE="${BITRATE%\"}"; BITRATE="${BITRATE#\"}" ;;
      LIBRESPOT_ZEROCONF_PORT=*) ZPORT="${line#LIBRESPOT_ZEROCONF_PORT=}"; ZPORT="${ZPORT%\"}"; ZPORT="${ZPORT#\"}" ;;
    esac
  done < /etc/raspotify/conf
fi
exec /usr/bin/librespot \
  --name "$NAME" \
  --backend pulseaudio \
  --device-type speaker \
  --bitrate "$BITRATE" \
  --mixer softvol \
  --volume-ctrl fixed \
  --initial-volume 100 \
  --zeroconf-port "$ZPORT" \
  --onevent /var/lib/raspotify/onevent.sh \
  --cache /var/cache/raspotify \
  --system-cache /var/lib/raspotify \
  --verbose
EOS
chmod 755 /usr/local/bin/traum-raspotify.sh

UNIT_DIR=/home/li/.config/systemd/user
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/traum-volume-sync.service" <<'EOF'
[Unit]
Description=Traumuhr: sync myMPD volume to Pulse (Spotify + Radio)
After=pipewire-pulse.service mpd.service
Wants=pipewire-pulse.service

[Service]
Type=simple
Restart=always
RestartSec=2
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
ExecStart=/usr/local/bin/traum-volume-sync.sh

[Install]
WantedBy=default.target
EOF
chown -R li:li /home/li/.config/systemd

# Start loud-ish default
export XDG_RUNTIME_DIR=/run/user/1000
export PULSE_SERVER=unix:/run/user/1000/pulse/native
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  mpc --quiet volume 85 || true
/usr/local/bin/traum-volume-apply.sh

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user daemon-reload
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user enable --now traum-volume-sync.service
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service
sleep 2

echo -n 'sync='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active traum-volume-sync.service
echo
echo -n 'raspotify='; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user is-active raspotify.service
echo
echo -n 'mpc '; runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc volume
pactl get-sink-volume @DEFAULT_SINK@

# quick test: mpc 50 → pulse 100%, mpc 85 → pulse 170%
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc --quiet volume 50
sleep 0.5
echo -n 'test50 '; pactl get-sink-volume @DEFAULT_SINK@ | head -1
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc --quiet volume 85
sleep 0.5
echo -n 'test85 '; pactl get-sink-volume @DEFAULT_SINK@ | head -1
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
