#!/usr/bin/env python3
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

# mark start
_, stdout, _ = c.exec_command("date -u +%Y-%m-%dT%H:%M:%SZ", timeout=10)
start = stdout.read().decode().strip()
print(f"WATCH_FROM {start}", flush=True)

deadline = time.time() + 90
seen = set()
while time.time() < deadline:
    cmd = (
        f"echo {PASS!r} | sudo -S -p '' journalctl -u raspotify --since '{start}' "
        "--no-pager -o cat 2>/dev/null | "
        "grep -iE 'Authenticated|Country|Loading|Play|Pause|Sink|Pulse|Alsa|ERROR|WARN|Connecting|Session|event' || true"
    )
    _, stdout, _ = c.exec_command(cmd, timeout=20)
    text = stdout.read().decode("utf-8", "replace")
    for line in text.splitlines():
        line = line.strip()
        if not line or line in seen:
            continue
        seen.add(line)
        print(line, flush=True)
        low = line.lower()
        if "authenticated as" in low or "pulseaudi sink" in low or "using audio sink" in low:
            print(">>> CONNECT LOOKS GOOD", flush=True)
        if "device or resource busy" in low or "audio sink error" in low:
            print(">>> STILL BUSY/SINK ERROR", flush=True)
    time.sleep(2)

print("---DONE---", flush=True)
c.close()
