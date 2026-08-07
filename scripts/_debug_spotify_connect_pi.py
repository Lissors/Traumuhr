#!/usr/bin/env python3
"""Deep-debug why Spotify app may not see Traumuhr Connect device."""
from __future__ import annotations
import os

import base64
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE = r"""
set +e
echo '=== service ==='
systemctl is-active raspotify
ps aux | grep librespot | grep -v grep
echo '=== journal last 80 ==='
journalctl -u raspotify -n 80 --no-pager 2>&1
echo '=== conf relevant ==='
grep -nE 'LIBRESPOT_(NAME|BACKEND|ZEROCONF|DISABLE_DISCOVERY|BITRATE|DEVICE_TYPE|VERBOSE|ONEVENT|USERNAME|PASSWORD|ACCESS)' /etc/raspotify/conf
echo '=== drop-ins ==='
ls -la /etc/systemd/system/raspotify.service.d/ 2>/dev/null
cat /etc/systemd/system/raspotify.service.d/*.conf 2>/dev/null
echo '=== unit ==='
systemctl cat raspotify 2>&1 | head -60
echo '=== listen ==='
ss -luntp | grep -E 'librespot|36723|5353'
echo '=== avahi ==='
systemctl is-active avahi-daemon
avahi-browse -r _spotify-connect._tcp -t 2>&1 | head -50
echo '=== firewall ==='
nft list ruleset 2>/dev/null | head -40 || iptables -L -n 2>/dev/null | head -30
echo '=== wifi iface ==='
ip -4 addr show wlan0 2>/dev/null | head -8
ip -4 route | head -5
echo '=== mdns test from self ==='
getent hosts Traumuhr.local 2>/dev/null || true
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
