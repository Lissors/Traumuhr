#!/usr/bin/env python3
from __future__ import annotations
import os

import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")

CMDS = [
    "uptime; who; systemctl is-system-running || true",
    "cat /boot/firmware/cmdline.txt",
    "ls -la /tmp/traum-cmdline-restored 2>/dev/null; ls /etc/systemd/system/traum-restore* 2>/dev/null || true",
    "systemctl --no-pager --failed || true",
    "systemctl --no-pager status plymouth-quit.service plymouth-start.service plymouth-read-write.service 2>&1 | head -80",
    "systemctl --no-pager status traumuhr.service 2>&1 | head -40",
    "systemctl --user --no-pager status traumuhr.service 2>&1 | head -40",
    "ps -eo pid,etime,cmd | grep -E 'plymouth|labwc|kanshi|menu.py|pi_kiosk|wf-panel|pcmanfm|swaybg|greet' | grep -v grep || true",
    "grep -rni 'Welcome to Raspberry' /usr/share/plymouth /etc/xdg /home/li/.config 2>/dev/null | head -30 || true",
    "ls /etc/xdg/autostart 2>/dev/null | head -40",
    "cat /home/li/.config/labwc/autostart 2>/dev/null | head -40",
    "journalctl -b --no-pager -p err..warning | tail -50",
    "journalctl -b --no-pager | grep -iE 'plymouth|welcome|labwc|kanshi|traumuhr|desktop' | tail -60",
    "loginctl show-session $(loginctl | awk '/li/ && /seat0/{print $1; exit}') -p Type -p State -p Display 2>/dev/null || true",
    "cat /tmp/kanshi.log 2>/dev/null | tail -20; tail -30 /tmp/traum_hub.log 2>/dev/null; tail -30 /tmp/traumuhr.log 2>/dev/null",
]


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
    for cmd in CMDS:
        print("====")
        print(cmd[:120])
        _, o, e = c.exec_command(cmd, timeout=45)
        out = o.read().decode("utf-8", "replace").rstrip()
        err = e.read().decode("utf-8", "replace").rstrip()
        if out:
            print(out)
        if err:
            print("ERR", err[:1000])
        print()
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
