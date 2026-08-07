#!/usr/bin/env python3
"""Prüfen ob Handy (.203/.99) vom Pi aus noch erreichbar ist."""
from __future__ import annotations
import os

import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").rstrip()


print(
    sh(
        """
for ip in 192.168.2.203 192.168.2.99 192.168.2.109 192.168.2.1; do
  echo "=== ping $ip ==="
  ping -c 2 -W 1 $ip || echo FAIL
done
echo '=== arp after ==='
ip neigh show | grep 192.168.2
echo '=== last phone log ts ==='
echo piin | sudo -S grep -E '192\\.168\\.2\\.(203|99)' /var/log/nginx/access.log | tail -3
date
"""
    )
)
c.close()
