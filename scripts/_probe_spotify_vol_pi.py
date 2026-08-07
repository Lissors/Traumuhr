#!/usr/bin/env python3
"""Probe raspotify/librespot volume setup on Pi."""
from __future__ import annotations
import os

import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)

cmds = [
    "bash -lc 'p=$(pgrep -n librespot); echo pid=$p; tr \"\\0\" \" \" < /proc/$p/cmdline; echo'",
    "grep -nE 'volume-ctrl|initial-volume|volume_changed|apply_ui_volume' "
    "/usr/local/bin/traum-raspotify.sh /var/lib/raspotify/onevent.sh | head -40",
    "grep LIBRESPOT_INITIAL_VOLUME /etc/raspotify/conf || true",
    "python3 -c \"print(open('/var/lib/raspotify/volume').read().strip())\" 2>/dev/null || echo novol",
    "tail -20 /tmp/traum-spotify-vol.log 2>/dev/null || echo nolog",
    "librespot --help 2>&1 | grep -iE 'volume|mixer' || true",
    "mpc volume; pactl get-sink-volume @DEFAULT_SINK@ | head -1",
]
for cmd in cmds:
    print("===", cmd[:100])
    _, o, e = c.exec_command(cmd, timeout=25)
    print((o.read() + e.read()).decode("utf-8", "replace"))
c.close()
