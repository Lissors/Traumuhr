#!/usr/bin/env python3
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


time.sleep(2)
procs = run("pgrep -af traumuhr")
if " -m traumuhr" not in procs and "python3 -m traumuhr" not in procs:
    print("display_missing → relaunch")
    run("printf 'traumuhr\\n' > /run/user/1000/traum-launch-target")
    time.sleep(3)
    run("pgrep -af traumuhr")

run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr.alarm_cfg import pct_to_gain; "
    "print([(p,round(pct_to_gain(p),6)) for p in (1,2,40,50,100)]); "
    "assert abs(pct_to_gain(1)-0.003665)<1e-4; "
    "assert abs(pct_to_gain(2)-0.010965)<1e-4; "
    "print('ok')\""
)
run(
    "grep -n -- '-0.3 + 1.3' "
    "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html "
    "/var/www/traumuhr/sounds.html"
)
print("VERIFY_DONE")
c.close()
