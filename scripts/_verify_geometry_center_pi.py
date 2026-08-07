#!/usr/bin/env python3
"""Verify centered geometry deploy + restart traum-web if needed."""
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


print("--- traum-web ---")
active = run("systemctl --user is-active traum-web.service; echo EXIT:$?")
# Restart without waiting forever: use timeout wrapper
run("systemctl --user restart traum-web.service; echo restart_sent")
time.sleep(2.5)
run("systemctl --user is-active traum-web.service; echo EXIT:$?")

print("--- processes ---")
run("pgrep -af 'run_web.py|/usr/bin/python3 -m traumuhr'")

print("--- http ---")
run("curl -s -m 3 -o /dev/null -w 'web=%{http_code}\\n' http://127.0.0.1:8080/api/status")
run("curl -s -m 3 -o /dev/null -w 'live=%{http_code}\\n' http://127.0.0.1:8080/live")

print("--- config ---")
run(
    "cd /home/li/Traumuhr_Raspberry; PYTHONPATH=. python3 -c "
    "\"from traumuhr import config; "
    "print('DIAL_X', config.DIAL_X); "
    "print('PEND_X', config.PEND_X); "
    "print('TOP_D', config.PASSEPARTOUT_TOP_D); "
    "print('BOT_D', config.PASSEPARTOUT_BOT_D); "
    "print('TOP_C', config.PASSEPARTOUT_TOP_C); "
    "print('BOT_C', config.PASSEPARTOUT_BOT_C); "
    "assert config.DIAL_X == 0 and config.PEND_X == 0; "
    "assert config.PASSEPARTOUT_TOP_D == 600; "
    "assert config.PASSEPARTOUT_TOP_C == (300.0, 300.0); "
    "print('ok')\""
)
c.close()
print("VERIFY_DONE")
