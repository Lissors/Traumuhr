#!/usr/bin/env python3
"""Follow raspotify journal for ~90s while user connects from Spotify."""
from __future__ import annotations
import os

import sys
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
chan = c.get_transport().open_session()
chan.settimeout(100)
chan.get_pty()
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' journalctl -u raspotify -f -n 8 --no-pager")
print("WATCHING raspotify — jetzt in Spotify verbinden…", flush=True)
start = time.time()
while time.time() - start < 90:
    try:
        chunk = chan.recv(4096)
    except Exception:
        break
    if not chunk:
        break
    print(chunk.decode("utf-8", "replace"), end="", flush=True)
print("\n--- END WATCH ---", flush=True)
try:
    chan.close()
except Exception:
    pass
c.close()
