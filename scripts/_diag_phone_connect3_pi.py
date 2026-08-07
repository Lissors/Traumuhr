#!/usr/bin/env python3
"""Spotify / Connect / weitere Connect-Dienste prüfen."""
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


for title, cmd in [
    ("raspotify/librespot", "systemctl --user is-active raspotify 2>/dev/null; systemctl is-active raspotify 2>/dev/null; pgrep -af librespot || echo NO_LIBRESPOT; pgrep -af raspotify || true"),
    ("avahi/mdns", "systemctl is-active avahi-daemon; avahi-browse -atk 2>/dev/null | head -20 || true"),
    ("hostname", "hostname; hostname -I; cat /etc/hostname"),
    ("firewall nft", "echo piin | sudo -S nft list ruleset 2>/dev/null | head -60 || echo no-nft"),
    ("iptables", "echo piin | sudo -S iptables -S 2>/dev/null | head -40"),
    ("recent nginx phone-ish", "echo piin | sudo -S tail -80 /var/log/nginx/access.log 2>/dev/null | awk '{print $1,$7,$9}' | tail -40"),
    ("wlan html via nginx", "curl -sS -m 3 -o /dev/null -w '%{http_code} %{url_effective}\\n' http://127.0.0.1/wlan; curl -sk -m 3 -o /dev/null -w '%{http_code}\\n' https://127.0.0.1/uebersetzer"),
    ("hub status via nginx", "curl -sS -m 3 http://127.0.0.1/hub-boot/status; echo; curl -sk -m 3 https://127.0.0.1/hub-boot/status; echo"),
]:
    print(f"\n=== {title} ===")
    print(sh(cmd)[:3500])

c.close()
