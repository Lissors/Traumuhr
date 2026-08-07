#!/usr/bin/env python3
"""Careful Traumuhr restart + verify milder <2% factor on Pi."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def run(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    return out


print("=== procs before ===")
run("pgrep -af 'python3.*(traumuhr|run_web)' || true")

print("=== kill run_web ===")
run("pkill -9 -f traumuhr/run_web.py || true")
time.sleep(0.8)
run(
    "nohup env PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo web_started"
)
time.sleep(1)

print("=== relaunch display ===")
run("pkill -f '/usr/bin/python3 -m traumuhr' || true")
time.sleep(0.5)
run("printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; echo display_relaunch")
time.sleep(3)

print("=== procs after ===")
run("pgrep -af 'python3.*(traumuhr|run_web)' || true")

print("=== verify curve ===")
run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr.alarm_cfg import pct_to_gain; "
    "print([(p,round(pct_to_gain(p),6)) for p in (1,2,40,50,100)]); "
    "assert abs(pct_to_gain(1)-0.006545)<1e-4; "
    "assert abs(pct_to_gain(2)-0.010965)<1e-4; "
    "print('curve_ok')\""
)

print("=== factor source ===")
run(
    "grep -n '0.25 + 0.75' "
    "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html "
    "/var/www/traumuhr/sounds.html"
)

print("=== alarm.json mtime (untouched check) ===")
run(
    "stat -c '%y %n' /home/li/Traumuhr_Raspberry/data/alarm.json "
    "/home/li/.config/traumuhr/alarm.json "
    "/home/li/Traumuhr_Raspberry/traumuhr/alarm.json "
    "2>/dev/null || true"
)

print("DONE")
c.close()
