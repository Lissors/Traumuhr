#!/usr/bin/env python3
"""Force-restart traum-web after geometry deploy (systemctl can hang)."""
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

env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)


def run(cmd: str, t: int = 20) -> str:
    print(">>", cmd[:100])
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    if out:
        print(out)
    return out


# Reset stuck unit without waiting on restart
run(env + "systemctl --user reset-failed traum-web.service; echo reset_ok", t=15)
run("pkill -9 -f traumuhr/run_web.py; echo kill_done")
time.sleep(0.8)
# Prefer systemd start; fall back to nohup
started = run(env + "systemctl --user start traum-web.service; echo start_sent", t=20)
time.sleep(2.0)
active = run(env + "systemctl --user is-active traum-web.service; echo EXIT:$?")
pids = run("pgrep -af run_web.py")
if "active" not in active and not pids:
    run(
        "nohup env PYTHONPATH=/home/li/Traumuhr_Raspberry "
        "/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
        ">/tmp/traum-web.log 2>&1 & echo started_$!"
    )
    time.sleep(1.5)
    run("pgrep -af run_web.py")

run("curl -s -m 3 -o /dev/null -w 'web=%{http_code}\\n' http://127.0.0.1:8080/api/status")
run("curl -s -m 3 -o /dev/null -w 'live=%{http_code}\\n' http://127.0.0.1:8080/live")
run("pgrep -af '/usr/bin/python3 -m traumuhr'")
run(
    "cd /home/li/Traumuhr_Raspberry; PYTHONPATH=. python3 -c "
    "\"from traumuhr import config; "
    "print(config.DIAL_X, config.PEND_X, config.PASSEPARTOUT_TOP_D, "
    "config.PASSEPARTOUT_TOP_C, config.PASSEPARTOUT_BOT_C)\""
)
c.close()
print("WEB_FIX_DONE")
