#!/usr/bin/env python3
"""Probe raspotify / MPD stream readiness on Pi."""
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
echo '=== raspotify ==='
systemctl is-active raspotify 2>/dev/null
systemctl is-enabled raspotify 2>/dev/null
systemctl status raspotify --no-pager -l 2>&1 | head -50
echo '=== conf ==='
cat /etc/raspotify/conf 2>/dev/null | head -60
echo '=== ports ==='
ss -luntp 2>/dev/null | grep -E '4070|57621|5353|8000|8001|8081|6600' || true
echo '=== avahi ==='
systemctl is-active avahi-daemon 2>/dev/null
echo '=== mpd ==='
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
systemctl --user is-active traumuhr-mpd
mpc outputs 2>/dev/null || true
which lame ffmpeg 2>/dev/null
dpkg -l | grep -E 'raspotify|librespot|lame|mpd' | awk '{print $2,$3}'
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
