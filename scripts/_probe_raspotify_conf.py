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
set +e
echo '=== LIBRESPOT vars ==='
grep -nE 'LIBRESPOT_|^[A-Z]' /etc/raspotify/conf | head -80
echo '=== journal ==='
journalctl -u raspotify -n 40 --no-pager 2>&1
echo '=== process ==='
ps aux | grep -E 'librespot|raspotify' | grep -v grep
echo '=== zeroconf / name ==='
avahi-browse -r _spotify-connect._tcp -t 2>&1 | head -40
avahi-browse -a -t 2>&1 | grep -iE 'spot|traum|raspo' | head -20
echo '=== lame ==='
dpkg -l lame 2>/dev/null | tail -1
which lame || true
ls /usr/lib/*/mpd/encoder* 2>/dev/null | head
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
