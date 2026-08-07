#!/usr/bin/env python3
"""Tiefer: nginx phone routes, hub-boot, clients on LAN, wifi.json."""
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


for title, cmd in [
    ("wifi.json", "cat /home/li/Traumuhr_Raspberry/assets/wifi.json 2>/dev/null || echo NONE"),
    ("nginx sites", "ls -la /etc/nginx/sites-enabled/ 2>/dev/null; ls /etc/nginx/conf.d/ 2>/dev/null"),
    ("nginx hub-boot /ueb", "grep -RInE 'hub-boot|ueb|location|listen|proxy_pass' /etc/nginx/sites-enabled /etc/nginx/conf.d 2>/dev/null | head -80"),
    ("curl hub via nginx", "curl -sS -m 3 -o /dev/null -w 'http=%{http_code}\\n' http://127.0.0.1/hub-boot/status; curl -sk -m 3 -o /dev/null -w 'https=%{http_code}\\n' https://127.0.0.1/hub-boot/status; curl -sS -m 3 http://127.0.0.1:8083/status || true"),
    ("arp neighbors", "ip neigh show | head -40"),
    ("iw link", "iw dev wlan0 link; iwconfig wlan0 2>/dev/null | head -10"),
    ("hostapd/AP active?", "nmcli -f GENERAL,IP4,WIFI connection show Traumuhr-AP 2>/dev/null | head -40"),
    ("ufw/iptables", "sudo -n iptables -L INPUT -n 2>/dev/null | head -25 || echo no-ipt; sudo -n nft list ruleset 2>/dev/null | head -40 || true"),
    ("http access log recent", "sudo -n tail -40 /var/log/nginx/access.log 2>/dev/null || tail -40 /var/log/nginx/access.log 2>/dev/null || echo no-log"),
    ("error log", "sudo -n tail -30 /var/log/nginx/error.log 2>/dev/null || true"),
]:
    print(f"\n=== {title} ===")
    print(sh(cmd)[:4000])

c.close()
