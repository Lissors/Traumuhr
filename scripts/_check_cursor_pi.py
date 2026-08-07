#!/usr/bin/env python3
from __future__ import annotations
import os

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

CMDS = [
    "cat /home/li/.config/labwc/rc.xml 2>/dev/null | head -100",
    "echo '---ENV---'; cat /home/li/.config/labwc/environment 2>/dev/null; echo",
    "echo '---ICONS---'; ls -la /home/li/.icons/traum-invisible/cursors 2>/dev/null || echo none; echo",
    "echo '---CSS---'; curl -s http://127.0.0.1:8081/custom.css | head -20; echo",
    "echo '---PKGS---'; dpkg -l | grep -iE 'unclutter|labwc|wlroots' | head -20; echo",
    "echo '---PS---'; ps -u li -o pid,cmd | grep -iE 'labwc|chromium|menu|session|unclutter' | grep -v grep; echo",
    "echo '---SEAT---'; loginctl show-session $(loginctl | awk '/li/ {print $1; exit}') -p Type -p Desktop 2>/dev/null; echo",
]


def main() -> None:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    for cmd in CMDS:
        _, o, e = c.exec_command(cmd, timeout=30)
        print(o.read().decode("utf-8", "replace"), end="")
        err = e.read().decode("utf-8", "replace")
        if err:
            print(err, end="")
        print()
    c.close()


if __name__ == "__main__":
    main()
