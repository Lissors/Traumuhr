#!/usr/bin/env python3
"""Diagnose: warum Handy sich nicht verbinden kann."""
from __future__ import annotations
import os

import socket
import sys
import urllib.error
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")


def sh(c: paramiko.SSHClient, cmd: str, t: int = 25) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    return (out + (("\n" + err) if err.strip() else "")).rstrip()


print("=== lokal: Pi erreichbar? ===")
for port in (22, 80, 443, 8080, 8083, 8084, 8085):
    s = socket.socket()
    s.settimeout(1.5)
    try:
        s.connect((HOST, port))
        print(f"  {HOST}:{port} open")
    except OSError as e:
        print(f"  {HOST}:{port} FAIL {e}")
    finally:
        s.close()

for url in (
    f"http://{HOST}/",
    f"https://{HOST}/",
    f"http://{HOST}:8080/",
    f"http://{HOST}:8083/",
    f"http://{HOST}:8085/wlan",
):
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=4, context=__import__("ssl")._create_unverified_context() if url.startswith("https") else None) as r:
            print(f"  GET {url} -> {r.status} len={len(r.read(200))}")
    except Exception as e:
        print(f"  GET {url} -> {type(e).__name__}: {e}")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username=USER, password=PASS, timeout=20, allow_agent=False, look_for_keys=False)

checks = [
    ("nmcli device", "nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device"),
    ("nmcli wifi", "nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list 2>/dev/null | head -20"),
    ("connections", "nmcli -t -f NAME,TYPE,DEVICE,STATE connection show --active"),
    ("ip addr", "ip -4 addr show | sed -n '/^[0-9]/s/p;/inet /p'"),
    ("routes", "ip route | head -15"),
    ("AP/hotspot", "nmcli -t connection show | grep -iE 'ap|hotspot|Traumuhr' || true"),
    ("wifi radio", "nmcli radio wifi; rfkill list 2>/dev/null | head -20"),
    ("nginx", "systemctl is-active nginx; ss -lntp | grep -E ':80|:443|:808' || true"),
    ("hub/wifi_web", "pgrep -af 'wifi_web|hub_launcher|run_web' || true"),
    ("wlan page", "curl -sS -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8085/wlan || echo FAIL"),
    ("portal", "curl -sS -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1/ || echo FAIL"),
    ("dmesg wifi", "dmesg | grep -iE 'wlan|brcm|wifi|firmware' | tail -15 || true"),
    ("journal nm", "journalctl -u NetworkManager -n 40 --no-pager 2>/dev/null | tail -40"),
]
for title, cmd in checks:
    print(f"\n=== {title} ===")
    print(sh(c, cmd)[:3500])

c.close()
print("\nDONE")
