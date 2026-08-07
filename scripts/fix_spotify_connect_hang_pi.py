#!/usr/bin/env python3
"""Fix Spotify Connect hanging on 'Verbindung wird hergestellt'.

Typical cause on Traumuhr: raspotify PrivateUsers/ProtectHome blocks
Pulse/PipeWire sink open during Connect handshake → client spins forever.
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
set -e
CONF=/etc/raspotify/conf

# Prefer ALSA→PipeWire (works with DeviceAllow=char-alsa in unit)
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=alsa/' "$CONF"
sed -i 's/^#\?LIBRESPOT_DEVICE=.*/LIBRESPOT_DEVICE=default/' "$CONF"
grep -q '^LIBRESPOT_BACKEND=' "$CONF" || echo 'LIBRESPOT_BACKEND=alsa' >> "$CONF"
grep -q '^LIBRESPOT_DEVICE=' "$CONF" || echo 'LIBRESPOT_DEVICE=default' >> "$CONF"

sed -i 's/^#\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' "$CONF"
sed -i 's/^#\?LIBRESPOT_ZEROCONF_BACKEND=.*/LIBRESPOT_ZEROCONF_BACKEND=avahi/' "$CONF"
sed -i 's/^#\?LIBRESPOT_DEVICE_TYPE=.*/LIBRESPOT_DEVICE_TYPE=speaker/' "$CONF"
sed -i 's/^LIBRESPOT_DISABLE_DISCOVERY=/#LIBRESPOT_DISABLE_DISCOVERY=/' "$CONF" || true
sed -i 's/^LIBRESPOT_DISABLE_CREDENTIAL_CACHE=/#LIBRESPOT_DISABLE_CREDENTIAL_CACHE=/' "$CONF" || true
sed -i 's/^#\?LIBRESPOT_INITIAL_VOLUME=.*/LIBRESPOT_INITIAL_VOLUME=50/' "$CONF"
grep -q '^LIBRESPOT_INITIAL_VOLUME=' "$CONF" || echo 'LIBRESPOT_INITIAL_VOLUME=50' >> "$CONF"

# Fixed discovery port (easier for firewall / debugging)
sed -i 's/^#\?LIBRESPOT_ZEROCONF_PORT=.*/LIBRESPOT_ZEROCONF_PORT=57621/' "$CONF"
grep -q '^LIBRESPOT_ZEROCONF_PORT=' "$CONF" || echo 'LIBRESPOT_ZEROCONF_PORT=57621' >> "$CONF"

# Override hardening that breaks audio + cross-user sockets
mkdir -p /etc/systemd/system/raspotify.service.d
cat > /etc/systemd/system/raspotify.service.d/traum.conf << 'EOF'
[Service]
PrivateUsers=false
ProtectHome=false
# keep pulse env as fallback if someone switches backend
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
EOF
# remove old pulse-only drop-in name clash content by overwriting pulse.conf too
cat > /etc/systemd/system/raspotify.service.d/pulse.conf << 'EOF'
[Service]
PrivateUsers=false
ProtectHome=false
EOF

systemctl daemon-reload
systemctl reset-failed raspotify || true
systemctl restart raspotify
sleep 2
systemctl is-active raspotify

echo '=== listen ==='
ss -lntp | grep -E 'librespot|57621' || ss -lntp | grep librespot || true

echo '=== journal ==='
journalctl -u raspotify -n 25 --no-pager

echo '=== alsa default ==='
sudo -u li aplay -L 2>/dev/null | head -20 || true

echo '=== quick http to discovery ==='
PORT=$(ss -lntp | sed -n 's/.*:\([0-9]*\).*librespot.*/\1/p' | head -1)
echo PORT=$PORT
if [ -n "$PORT" ]; then
  timeout 2 curl -sS "http://127.0.0.1:${PORT}/" | head -c 300 || echo CURL_FAIL
  echo
fi

echo '=== avahi ==='
timeout 4 avahi-browse -r _spotify-connect._tcp -t 2>&1 | grep -A3 Traumuhr | head -15 || true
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
    "DONE — In Spotify erneut Traumuhr waehlen.\n"
    "Wenn es wieder haengt: 10s warten und nochmal tippen.",
    flush=True,
)
