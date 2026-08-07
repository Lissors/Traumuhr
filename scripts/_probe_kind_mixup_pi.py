#!/usr/bin/env python3
"""Probe which mode each sound-test API actually starts on Pi."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"


def sh(c: paramiko.SSHClient, cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

print("=== handlers sounds.html ===")
print(
    sh(
        c,
        "grep -nE 'toggleTest|testTick|testAlarm|testChime|btnTest|playBrowser' "
        "/var/www/traumuhr/sounds.html | head -60",
    )
)
print("=== chime handlers ===")
print(sh(c, "sed -n '379,420p' /home/li/Traumuhr_Raspberry/traumuhr/chime.py"))

print("=== stop leftover ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.2)

for kind, cmd in (
    ("tick", "testTickStart"),
    ("chime", "testChimeStart"),
    ("alarm", "testAlarmStart"),
):
    print(f"=== {kind.upper()} via {cmd} ===")
    print("start:", sh(c, f"curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd={cmd}'"))
    for i in range(6):
        time.sleep(0.5)
        st = sh(
            c,
            "curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus",
        )
        print(f"  t+{(i+1)*0.5:.1f}s {st}")
    print("stop:", sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
    time.sleep(1.0)

print("=== display log lines ===")
print(
    sh(
        c,
        "pgrep -af 'traumuhr|run_web' | head -20; "
        "ls -lt /tmp/traum*.log /home/li/Traumuhr_Raspberry/*.log 2>/dev/null | head -8; "
        "dmesg 2>/dev/null | tail -1 >/dev/null; "
        "journalctl --user -n 30 --no-pager 2>/dev/null | grep -iE 'Alarm|Tick|Chime|test' | tail -40",
    )
)

# Find where stdout of display goes
print("=== find Alarm: test prints ===")
print(
    sh(
        c,
        "grep -RIn --include='*.log' -E 'Alarm:|Tick:|Chime' /home/li /tmp /var/log 2>/dev/null | tail -40",
        t=60,
    )
)

print("DONE")
c.close()
