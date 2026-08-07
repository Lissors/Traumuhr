#!/usr/bin/env python3
"""Ensure Traumuhr display is running after config deploy."""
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


def run(cmd: str, t: int = 45) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(">>>", cmd)
    print(out or "(empty)")
    print()
    return out


run("cat /run/user/1000/traum-launch-target; echo ---; ls -l /run/user/1000/traum-launch-target")
run("pgrep -af python3 | head -40")
run("systemctl --user is-active traumuhr.service; systemctl --user is-active hub 2>/dev/null || true")
run("systemctl --user status traumuhr.service --no-pager -l | head -50")

# If hub menu watches launch-target, rewrite; also soft-restart traumuhr module via kiosk pattern
run(
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "pkill -f '/usr/bin/python3 -m traumuhr' || true; "
    "echo relaunch_signal_sent"
)
time.sleep(2)

# Prefer user service restart if menu doesn't auto-start module
active = run("systemctl --user is-active traumuhr.service")
procs = run("pgrep -af '[-]m traumuhr' || true")
if "traumuhr" not in procs or "bash -c" in procs and procs.count("traumuhr") <= 1:
    print("no display process yet — restarting user service")
    run(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user restart traumuhr.service; "
        "echo service_restarted"
    )
    time.sleep(4)
    run("systemctl --user is-active traumuhr.service")
    run("pgrep -af '[-]m traumuhr' || true")
    run("pgrep -af 'hub/menu.py' || true")

c.close()
print("DONE")
