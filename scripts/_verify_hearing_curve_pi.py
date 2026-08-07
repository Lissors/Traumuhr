#!/usr/bin/env python3
"""Verify hearing curve on Pi after deploy."""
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
run("pgrep -af 'python3.*(traumuhr|run_web)' || true")
run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr.alarm_cfg import pct_to_gain; "
    "print([(p,round(pct_to_gain(p),6)) for p in (1,2,40,50,100)]); "
    "import inspect; s=inspect.getsource(pct_to_gain); "
    "assert 'floor_old' not in s and 'floor_new' not in s; "
    "assert '0.05' not in s and 'p / 0.02' in s; "
    "assert abs(pct_to_gain(1)-0.005236)<1e-4; "
    "assert abs(pct_to_gain(2)-0.010965)<1e-4; "
    "assert abs(pct_to_gain(40)-0.063096)<1e-4; "
    "assert abs(pct_to_gain(50)-0.1)<1e-9; "
    "assert pct_to_gain(100)==1.0; "
    "print('pi_ok')\""
)
run(
    "grep -E 'floor_old|floor_new|FLOOR' /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py "
    "|| echo no_floor_affine"
)
run("grep -A8 'function pctToGain' /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html")
c.close()
print("VERIFY_DONE")
