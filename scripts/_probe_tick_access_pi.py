#!/usr/bin/env python3
"""Inspect nginx access for sound-test cmds + whether tick audio actually fires."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 45) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


print("=== recent alarmCmd kinds ===")
print(
    sh(
        "grep -oE 'alarmCmd\\?cmd=[A-Za-z]+' /var/log/nginx/access.log | "
        "sed 's/.*cmd=//' | sort | uniq -c | sort -nr"
    )
)
print("=== last 30 tick/alarm cmds ===")
print(
    sh(
        "grep -E 'alarmCmd\\?cmd=test(Tick|Alarm)' /var/log/nginx/access.log | tail -30"
    )
)
print("=== last 20 sounds page loads ===")
print(sh("grep -E 'GET /sounds' /var/log/nginx/access.log | tail -20"))

# Instrument: temporarily watch if Tick.wav is opened during test
print("=== tick start + check channel / open files ===")
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1)
pid = sh("pgrep -n -f 'python3 -m traumuhr' || true")
print("display pid", pid)
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'"))
time.sleep(2.5)
if pid.isdigit():
    print(
        sh(
            f"ls -l /proc/{pid}/fd 2>/dev/null | grep -iE 'Tick|Tock|alarm|wav|mp3' || true; "
            f"tr '\\0' ' ' < /proc/{pid}/cmdline; echo; "
            f"ls -l /proc/{pid}/cwd 2>/dev/null"
        )
    )
# status mode
print("status:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))

# Does tick pump get called? Check app.py
print("=== tick.pump call sites ===")
print(sh("grep -n 'tick' /home/li/Traumuhr_Raspberry/traumuhr/app.py | head -40"))

c.close()
print("DONE")
