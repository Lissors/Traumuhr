#!/usr/bin/env python3
"""Diagnose Spotify Connect stuck on 'Verbindung wird hergestellt'."""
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
echo '=== status ==='
systemctl is-active raspotify
ps aux | grep librespot | grep -v grep
echo '=== listen ==='
ss -luntp | grep librespot
PORT=$(ss -lntp | awk '/librespot/{match($4, /:([0-9]+)$/, a); print a[1]; exit}')
echo "PORT=$PORT"
echo '=== local curl zeroconf ==='
if [ -n "$PORT" ]; then
  curl -sS -m 3 "http://127.0.0.1:${PORT}/" | head -c 400; echo
  curl -sS -m 3 -X POST "http://127.0.0.1:${PORT}/" -d '' | head -c 200; echo
fi
echo '=== pulse ==='
ls -la /run/user/1000/pulse/native 2>&1
sudo -u root env XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native \
  pactl info 2>&1 | head -20
echo '=== unit hardening ==='
systemctl show raspotify -p User -p Group -p SupplementaryGroups -p ProtectHome -p PrivateUsers -p RestrictAddressFamilies -p Environment
echo '=== conf ==='
grep -E '^LIBRESPOT_' /etc/raspotify/conf
echo '=== recent journal (follow-ish) ==='
journalctl -u raspotify -n 60 --no-pager
echo '=== drop-in ==='
cat /etc/systemd/system/raspotify.service.d/*.conf 2>/dev/null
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
