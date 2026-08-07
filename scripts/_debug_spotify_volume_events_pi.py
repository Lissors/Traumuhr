#!/usr/bin/env python3
"""Watch librespot onevent / volume for ~45s while user moves Spotify slider."""
from __future__ import annotations
import os

import sys
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

# Instrument onevent temporarily to log all events
remote = r"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
cat > /tmp/onevent-debug.sh <<'EOS'
#!/bin/bash
echo "$(date -Is) EVENT=$PLAYER_EVENT VOLUME=${VOLUME-} VOL_LEFT=${VOLUME_LEFT-} VOL_RIGHT=${VOLUME_RIGHT-}" >> /tmp/traum-onevent.log
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"
case "$PLAYER_EVENT" in
  session_connected|playing|sink)
    mpc --quiet stop 2>/dev/null || true
    ;;
  volume_changed)
    echo "  applying VOLUME=$VOLUME" >> /tmp/traum-onevent.log
    if [[ -n "${VOLUME:-}" ]]; then
      pct=$(( VOLUME * 100 / 65535 ))
      echo "  pct=$pct" >> /tmp/traum-onevent.log
      mpc --quiet volume "$pct" 2>>/tmp/traum-onevent.log || echo "  mpc fail $?" >> /tmp/traum-onevent.log
      /usr/local/bin/traum-volume-apply.sh 2>>/tmp/traum-onevent.log || echo "  apply fail $?" >> /tmp/traum-onevent.log
      pactl get-sink-volume @DEFAULT_SINK@ >> /tmp/traum-onevent.log 2>&1
    else
      echo "  NO VOLUME ENV" >> /tmp/traum-onevent.log
      env | grep -i vol >> /tmp/traum-onevent.log || true
    fi
    ;;
esac
EOS
chmod 755 /tmp/onevent-debug.sh
: > /tmp/traum-onevent.log
# point raspotify onevent at debug (need sudo for /var/lib)
"""
_, o, e = c.exec_command(remote, timeout=20)
print(o.read().decode(), e.read().decode())

# sudo install debug onevent and restart
sudo = r"""
cp /tmp/onevent-debug.sh /var/lib/raspotify/onevent.sh
chmod 755 /var/lib/raspotify/onevent.sh
chown li:li /var/lib/raspotify/onevent.sh
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
  systemctl --user restart raspotify.service
sleep 2
echo restarted
"""
b64 = __import__("base64").b64encode(sudo.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(30)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
print(chan.recv(8000).decode("utf-8", "replace"))

print("WATCH 50s — bitte Spotify-Lautstaerke am Handy aendern…", flush=True)
deadline = time.time() + 50
seen = ""
while time.time() < deadline:
    _, o, _ = c.exec_command("cat /tmp/traum-onevent.log 2>/dev/null; echo '---'; pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | head -1; mpc volume 2>/dev/null", timeout=10)
    text = o.read().decode("utf-8", "replace")
    if text != seen:
        # print only new part
        if text.startswith(seen):
            print(text[len(seen):], end="", flush=True)
        else:
            print(text, flush=True)
        seen = text
    time.sleep(2)

print("\nDONE", flush=True)
c.close()
