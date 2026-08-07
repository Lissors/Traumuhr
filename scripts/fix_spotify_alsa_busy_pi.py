#!/usr/bin/env python3
"""Fix Spotify Connect crash: ALSA device busy — use Pulse/PipeWire + pause MPD before sink."""
from __future__ import annotations
import os

import base64
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE = r"""
set -e
CONF=/etc/raspotify/conf

# Pause MPD now so device is free during restart/test
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc --quiet pause || true

# Pulse/PipeWire can mix; ALSA exclusive fights MPD
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' "$CONF"
sed -i '/^LIBRESPOT_DEVICE=/d' "$CONF"
sed -i 's/^#\?LIBRESPOT_EMIT_SINK_EVENTS=.*/LIBRESPOT_EMIT_SINK_EVENTS=/' "$CONF"
grep -q '^LIBRESPOT_EMIT_SINK_EVENTS=' "$CONF" || echo 'LIBRESPOT_EMIT_SINK_EVENTS=' >> "$CONF"
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' "$CONF"
grep -q '^LIBRESPOT_BACKEND=pulseaudio' "$CONF" || echo 'LIBRESPOT_BACKEND=pulseaudio' >> "$CONF"

# onevent: pause MPD before sink opens
cat > /var/lib/raspotify/onevent.sh << 'EOF'
#!/bin/bash
# Pause MPD so PipeWire/ALSA is free for Spotify
pause_mpd() {
  runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
    mpc --quiet pause 2>/dev/null || true
}
case "${PLAYER_EVENT:-}" in
  session_connected|playing|started|sink|sink_opened|preloading)
    pause_mpd
    ;;
esac
# also pause on any sink-related event name
case "${PLAYER_EVENT:-}" in
  *sink*) pause_mpd ;;
esac
EOF
chmod 755 /var/lib/raspotify/onevent.sh
sed -i '/LIBRESPOT_ONEVENT=/d' "$CONF"
echo 'LIBRESPOT_ONEVENT="/var/lib/raspotify/onevent.sh"' >> "$CONF"

# systemd: allow pulse + no private users
mkdir -p /etc/systemd/system/raspotify.service.d
cat > /etc/systemd/system/raspotify.service.d/traum.conf << 'EOF'
[Service]
PrivateUsers=false
ProtectHome=false
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
EOF
cat > /etc/systemd/system/raspotify.service.d/pulse.conf << 'EOF'
[Service]
PrivateUsers=false
ProtectHome=false
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
EOF

# pulse socket perms for root librespot
if [ -S /run/user/1000/pulse/native ]; then
  chmod 755 /run/user/1000 /run/user/1000/pulse 2>/dev/null || true
  chmod 777 /run/user/1000/pulse/native 2>/dev/null || true
fi

# ensure pipewire pulse is up for user li
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  systemctl --user start pipewire pipewire-pulse wireplumber 2>/dev/null || true
sleep 1

# test pulse as root with same env
if env XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native \
  pactl info >/tmp/pactl-root.txt 2>&1; then
  echo PULSE_OK
  head -8 /tmp/pactl-root.txt
else
  echo PULSE_FAIL
  cat /tmp/pactl-root.txt
fi

systemctl daemon-reload
systemctl reset-failed raspotify || true
systemctl restart raspotify
sleep 2
systemctl is-active raspotify
journalctl -u raspotify -n 20 --no-pager | sed -n '1,40p'
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
chan = c.get_transport().open_session()
chan.settimeout(90)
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
print(
    "FIX DRAUF — MPD ist pausiert. Jetzt nochmal Traumuhr in Spotify waehlen.",
    flush=True,
)
