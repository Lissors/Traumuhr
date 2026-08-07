#!/usr/bin/env python3
"""Relaunch Traumuhr display via hub launch-target."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def run(cmd: str, t: int = 25) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    if out:
        print(out)
    return out


# clear hold so menu can switch
run("rm -f /run/user/1000/traum-menu-hold")
run("pkill -f '/usr/bin/python3 -m traumuhr' || true")
time.sleep(0.5)
run("printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; chmod 644 /run/user/1000/traum-launch-target; cat /run/user/1000/traum-launch-target")

for i in range(8):
    time.sleep(1.5)
    out = run("pgrep -af '[-]m traumuhr' || true")
    if out and "python" in out and "run_web" not in out.replace("run_web", ""):
        # filter lines
        lines = [ln for ln in out.splitlines() if "-m traumuhr" in ln or "m traumuhr" in ln]
        lines = [ln for ln in lines if "run_web" not in ln and "pgrep" not in ln and "bash -c" not in ln]
        if lines:
            print("UP after", i + 1, "polls:", lines[0][:120])
            break
else:
    print("still down — try hub_launcher HTTP")
    run(
        "curl -s -m 3 'http://127.0.0.1:8083/launch?app=traumuhr' || "
        "curl -s -m 3 -X POST 'http://127.0.0.1:8083/api/launch' -d 'app=traumuhr' || true"
    )
    time.sleep(3)
    run("pgrep -af python3 | head -30")

run("pgrep -af run_web.py || true")
run("curl -s -m 3 -o /dev/null -w 'web=%{http_code}\\n' http://127.0.0.1:8080/api/status || true")
print("RELAUNCH_DONE")
c.close()
