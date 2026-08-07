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
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq pulseaudio-utils 2>/dev/null || true

# confirm conf
grep -E 'LIBRESPOT_(BACKEND|DEVICE|EMIT)' /etc/raspotify/conf

# pulse socket
ls -la /run/user/1000/pulse/native || echo NO_SOCKET
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 pactl info 2>&1 | head -12 || true
env XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native pactl info 2>&1 | head -12 || true

# ensure backend pulse and restart
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' /etc/raspotify/conf
sed -i '/^LIBRESPOT_DEVICE=/d' /etc/raspotify/conf
runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc --quiet pause || true
chmod 777 /run/user/1000/pulse/native 2>/dev/null || true
systemctl restart raspotify
sleep 2
journalctl -u raspotify -n 30 --no-pager | grep -iE 'backend|Pulse|Alsa|Authenticated|Published|ERROR' || journalctl -u raspotify -n 15 --no-pager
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
