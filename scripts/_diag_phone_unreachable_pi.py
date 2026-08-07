#!/usr/bin/env python3
"""Diagnose: Handy erreicht <pi-host> nicht."""
from __future__ import annotations
import os

import socket
import sys
import time
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
print("=== PC -> Pi jetzt ===")
for port in (80, 443, 8080, 8081):
    s = socket.socket()
    s.settimeout(2)
    try:
        s.connect((HOST, port))
        print(f"  :{port} OK")
    except OSError as e:
        print(f"  :{port} FAIL {e}")
    finally:
        s.close()

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").rstrip()


print("\n=== Pi WLAN/IP ===")
print(
    sh(
        """
nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device
ip -4 addr show wlan0
ip route | head -5
"""
    )
)

print("\n=== Nachbarn / Handys im LAN ===")
print(
    sh(
        """
ip neigh show nud reachable nud delay nud stale nud permanent 2>/dev/null
echo '---'
# ARP scan kurz
ping -c1 -W1 192.168.2.203 >/dev/null 2>&1 || true
ping -c1 -W1 192.168.2.1 >/dev/null 2>&1 || true
ip neigh show | grep -E '192\\.168\\.2\\.' | head -30
"""
    )
)

print("\n=== nginx listen / bind ===")
print(
    sh(
        """
ss -ltn | grep -E ':80|:443|:8080|:8081'
curl -sS -m2 -o /dev/null -w 'local80=%{http_code}\\n' http://127.0.0.1/
curl -sS -m2 -o /dev/null -w 'wlan80=%{http_code}\\n' http://<pi-host>/ || echo wlan80=FAIL
curl -sk -m2 -o /dev/null -w 'wlan443=%{http_code}\\n' https://<pi-host>/ || echo wlan443=FAIL
"""
    )
)

print("\n=== nginx letzte Requests (alle Clients, 2 Min) ===")
print(
    sh(
        r"""
echo piin | sudo -S awk -v since=$(date -d '3 minutes ago' '+%d/%b/%Y:%H:%M:%S' 2>/dev/null || date '+%d/%b/%Y:%H:%M') '
$0 ~ /27\/Jul\/2026/ {
  # print last lines with status
}
{print}
' /var/log/nginx/access.log 2>/dev/null | tail -25
"""
    )
)

print("\n=== nftables/iptables block? ===")
print(
    sh(
        """
echo piin | sudo -S iptables -L INPUT -n -v 2>/dev/null | head -30
echo '---'
echo piin | sudo -S nft list ruleset 2>/dev/null | head -50 || echo no-nft
"""
    )
)

print("\n=== WiFi power save / link ===")
print(
    sh(
        """
iwconfig wlan0 2>/dev/null || true
cat /sys/class/net/wlan0/operstate
cat /proc/net/wireless 2>/dev/null
# AP isolation can't be seen from Pi; check if gateway can ping us
ping -c2 -W1 192.168.2.1
"""
    )
)

print("\n=== recent phone hits to :80/:443 ===")
print(
    sh(
        r"""
echo piin | sudo -S grep '192.168.2.203' /var/log/nginx/access.log 2>/dev/null | tail -15
echo '--- other LAN clients today ---'
echo piin | sudo -S awk '$1 ~ /^192\.168\.2\./ && $1!=(os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(){print $1}' /var/log/nginx/access.log 2>/dev/null | sort | uniq -c | sort -rn | head
"""
    )
)

c.close()
print("\nDONE")
