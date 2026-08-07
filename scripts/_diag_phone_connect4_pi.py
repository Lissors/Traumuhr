#!/usr/bin/env python3
"""Nginx: fehlgeschlagene Handy-Requests + Spotify Connect Status."""
from __future__ import annotations
import os

import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=20, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").rstrip()


print("=== non-200 from phone ===")
print(
    sh(
        r"""echo piin | sudo -S awk '$1 ~ /^192\.168\.2\./ && $9 !~ /^2/ {print}' /var/log/nginx/access.log 2>/dev/null | tail -40"""
    )
)
print("\n=== recent phone hosts paths ===")
print(
    sh(
        r"""echo piin | sudo -S awk '$1=="192.168.2.203"{print $4,$7,$9}' /var/log/nginx/access.log 2>/dev/null | tail -30"""
    )
)
print("\n=== librespot / spotify ===")
print(
    sh(
        """
systemctl --user status raspotify --no-pager 2>&1 | head -25
systemctl status raspotify --no-pager 2>&1 | head -25
ls /etc/systemd/system/*raspo* /home/li/.config/systemd/user/*raspo* 2>/dev/null
pgrep -a librespot || echo NO_LIBRESPOT
ss -lunp | grep -E '5353|4070|57621' || true
"""
    )
)
print("\n=== avahi Traumuhr ===")
print(
    sh(
        """
avahi-browse -atrk 2>/dev/null | grep -iE 'spot|traum|connect' | head -20 || true
hostnamectl status 2>/dev/null | head -10
"""
    )
)
print("\n=== hub current ===")
print(sh("curl -sS -m 3 http://127.0.0.1:8083/status; echo; pgrep -af 'hub/menu|python3 -m traumuhr|multimedia/session' || true"))
c.close()
