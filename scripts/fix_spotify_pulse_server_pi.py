#!/usr/bin/env python3
"""Give raspotify access to user PipeWire/Pulse socket."""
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
mkdir -p /etc/systemd/system/raspotify.service.d
cat > /etc/systemd/system/raspotify.service.d/pulse.conf <<'EOF'
[Service]
Environment=LIBRESPOT_BACKEND=pulseaudio
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
Environment=XDG_RUNTIME_DIR=/run/user/1000
PrivateUsers=false
ProtectHome=false
RestrictNamespaces=false
EOF

sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' /etc/raspotify/conf
sed -i '/^LIBRESPOT_DEVICE=/d' /etc/raspotify/conf

runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus mpc --quiet pause || true
chmod 777 /run/user/1000/pulse/native 2>/dev/null || true

systemctl daemon-reload
systemctl restart raspotify
sleep 2
echo '=== env ==='
systemctl show raspotify -p Environment --no-pager
journalctl -u raspotify -n 15 --no-pager | grep -iE 'Pulse|Alsa|backend|Published|ERROR|Using' || journalctl -u raspotify -n 10 --no-pager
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
