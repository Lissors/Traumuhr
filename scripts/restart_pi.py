#!/usr/bin/env python3
"""Hard-restart Traumuhr on the Pi (free :8080)."""
from __future__ import annotations

import os
import sys
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    cmds = [
        "pkill -f 'python3 -m traumuhr' || true",
        "pkill -f run_traumuhr.sh || true",
        "fuser -k 8080/tcp 2>/dev/null || true",
        "sleep 1",
        "nohup bash /home/li/run_traumuhr.sh >/tmp/traumuhr_nohup.out 2>&1 & echo PID:$!",
        "sleep 3",
        "pgrep -afx 'python3 -m traumuhr' || pgrep -af 'python3 -m traumuhr' | grep -v netctl || (echo FAIL; tail -40 /tmp/traumuhr.log)",
    ]
    for cmd in cmds:
        print(">>>", cmd)
        _i, o, e = c.exec_command(cmd, timeout=30)
        time.sleep(0.05)
        sys.stdout.write(o.read().decode("utf-8", "replace"))
        sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
