#!/usr/bin/env python3
"""Cancel single-account OAuth attempt; restore LAN zeroconf discovery for all."""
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
# stop oauth helper
kill "$(cat /tmp/traum-spotify-oauth.pid 2>/dev/null)" 2>/dev/null || true
pkill -x librespot 2>/dev/null || true
sleep 1

CONF=/etc/raspotify/conf
# discovery for everyone on LAN — do NOT bind to one OAuth account
sed -i 's/^LIBRESPOT_DISABLE_DISCOVERY=/#LIBRESPOT_DISABLE_DISCOVERY=/' "$CONF" || true
# allow session credentials when someone connects (but no forced single login)
sed -i 's/^LIBRESPOT_DISABLE_CREDENTIAL_CACHE=/#LIBRESPOT_DISABLE_CREDENTIAL_CACHE=/' "$CONF" || true
sed -i 's/^#\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' "$CONF"
sed -i 's/^#\?LIBRESPOT_ZEROCONF_BACKEND=.*/LIBRESPOT_ZEROCONF_BACKEND=avahi/' "$CONF"
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' "$CONF"
sed -i 's/^#\?LIBRESPOT_DEVICE_TYPE=.*/LIBRESPOT_DEVICE_TYPE=speaker/' "$CONF"

# remove leftover oauth-only credentials? keep cache dir but discovery works either way
systemctl restart raspotify
sleep 2
systemctl is-active raspotify
journalctl -u raspotify -n 12 --no-pager
avahi-browse -r _spotify-connect._tcp -t 2>&1 | grep -A4 'Traumuhr' | head -20
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
_, o, _ = c.exec_command(
    f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
    timeout=60,
    get_pty=True,
)
print(o.read().decode("utf-8", "replace"))
c.close()
