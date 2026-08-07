#!/usr/bin/env python3
"""Verify Traumuhr is running after PASSEPARTOUT_TOP_D=594 deploy."""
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


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    return out


run("pgrep -af 'python3 -m traumuhr' || true")
run("cat /run/user/1000/traum-launch-target 2>/dev/null || echo no_target")
run(
    "pkill -f '/usr/bin/python3 -m traumuhr' || true; "
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "echo relaunch_sent"
)
time.sleep(5)
out = run("pgrep -af '/usr/bin/python3 -m traumuhr' || echo NOT_RUNNING")
run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr import config; "
    "print(config.PASSEPARTOUT_TOP_D, config.PASSEPARTOUT_TOP_C, config.VIDEO_SIZE)\""
)
c.close()
print("DONE", "ok" if "NOT_RUNNING" not in out and "traumuhr" in out else "check")
