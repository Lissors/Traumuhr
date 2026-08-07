#!/usr/bin/env python3
"""Spotify Connect Port / Zeroconf genauer prüfen."""
from __future__ import annotations
import os

import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=20, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 25) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").rstrip()


print(sh("""
echo '=== ss librespot ports ==='
ss -ltnup | grep -E '1146|57621|5353' || true
echo '=== avahi spotify resolve ==='
avahi-browse -r -t _spotify-connect._tcp 2>/dev/null | head -40
echo '=== journal connect attempts ==='
journalctl --user -u raspotify -n 80 --no-pager 2>/dev/null | grep -iE 'connect|discover|zeroconf|error|fail|client|session' | tail -40
echo '=== listen all librespot ==='
ls -l /proc/1146/fd 2>/dev/null | head -5
cat /proc/1146/net/udp 2>/dev/null | head -3
ss -ltnup 'sport = :57621' || true
ss -lunp 'sport = :57621' || true
ss -ltnp | grep 1146 || true
ss -lunp | grep 1146 || true
"""))
c.close()
