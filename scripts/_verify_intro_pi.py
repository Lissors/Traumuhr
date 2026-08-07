#!/usr/bin/env python3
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
    env = (
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export WAYLAND_DISPLAY=wayland-0; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
    )
    _, o, _ = c.exec_command(
        env
        + "/home/li/Traumuhr_Raspberry/hub/.venv/bin/python3 -c "
        "\"from PIL import ImageTk; print('venv_ImageTk_OK')\"; "
        "systemctl --user restart traumuhr.service; "
        "sleep 2; "
        "ps -eo pid,etime,cmd | grep intro.py | grep -v grep || echo NO_INTRO_YET",
        timeout=30,
    )
    print(o.read().decode("utf-8", "replace"))

    saw_intro = False
    for i in range(16):
        time.sleep(1)
        _, o2, _ = c.exec_command(
            "ps -eo pid,etime,cmd | grep -E 'intro.py|menu.py' | grep -v grep || echo NONE",
            timeout=10,
        )
        line = o2.read().decode("utf-8", "replace").rstrip()
        print(f"t+{i+3}s", line)
        if "intro.py" in line:
            saw_intro = True
        if saw_intro and "menu.py" in line and "intro.py" not in line:
            print("HANDOFF_OK intro -> menu")
            break
    _, o3, _ = c.exec_command("tail -20 /tmp/traum_hub.log", timeout=10)
    print(o3.read().decode("utf-8", "replace"))
    c.close()
    return 0 if saw_intro else 1


if __name__ == "__main__":
    raise SystemExit(main())
