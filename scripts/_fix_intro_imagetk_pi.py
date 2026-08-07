#!/usr/bin/env python3
"""Install PIL ImageTk on Pi and restart intro/hub."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    _, o, e = c.exec_command(
        f"echo {PASS} | sudo -S apt-get install -y python3-pil.imagetk 2>&1 | tail -20; "
        "python3 -c 'from PIL import ImageTk; print(\"ImageTk_OK\")'; "
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user restart traumuhr.service; "
        "sleep 1; systemctl --user is-active traumuhr.service",
        timeout=180,
    )
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print(err)
    time.sleep(12)
    _, o2, _ = c.exec_command(
        "ps -eo pid,etime,cmd | grep -E 'intro.py|menu.py' | grep -v grep; "
        "tail -25 /tmp/traum_hub.log",
        timeout=20,
    )
    print(o2.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
