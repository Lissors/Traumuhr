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
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
echo '=== status ==='
systemctl --user status raspotify.service --no-pager -l || true
echo '=== journal ==='
journalctl --user -u raspotify -n 40 --no-pager || true
echo '=== unit ==='
systemctl --user cat raspotify.service || true
echo '=== pulse ==='
pactl info 2>&1 | head -8 || true
echo '=== which librespot ==='
which librespot; librespot --help 2>&1 | head -5 || true
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
# run as li directly (no sudo) so --user works
chan = c.get_transport().open_session()
chan.settimeout(30)
chan.get_pty()
chan.exec_command(f"bash -lc {REMOTE!r}")
# Actually better write via base64
c.close()

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
_, stdout, stderr = c.exec_command(
    f"export XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
    f"echo {b64} | base64 -d | bash",
    timeout=40,
)
print(stdout.read().decode("utf-8", "replace"))
err = stderr.read().decode("utf-8", "replace")
if err:
    print("STDERR:", err)
c.close()
