#!/usr/bin/env python3
import os
import sys

import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(
    (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username=os.environ.get("TRAUMUHR_PI_USER", "li"),
    password=os.environ["TRAUMUHR_PI_PASS"],
    timeout=15,
    allow_agent=False,
    look_for_keys=False,
)
for cmd in (
    "pgrep -af traumuhr || echo NO_PROC",
    "tail -50 /tmp/traumuhr.log 2>/dev/null || echo NO_LOG",
    "ls -la /run/user/1000/wayland-0 2>/dev/null || echo NO_WAYLAND",
):
    print("===", cmd)
    _i, o, e = c.exec_command(cmd, timeout=20)
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))
c.close()
