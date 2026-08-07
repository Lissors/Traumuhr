#!/usr/bin/env python3
"""Launch Traumuhr on the Pi graphical session."""
from __future__ import annotations

import os
import sys
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"


def main() -> int:
    if not PASS:
        print("Set TRAUMUHR_PI_PASS", file=sys.stderr)
        return 2
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )

    launcher = f"""#!/bin/bash
set -e
cd {REMOTE}
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
export SDL_VIDEODRIVER=wayland
pkill -f 'python3 -m traumuhr' 2>/dev/null || true
sleep 0.3
python3 -m traumuhr >> /tmp/traumuhr.log 2>&1
"""
    sftp = c.open_sftp()
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(launcher)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    sftp.close()

    # foreground test first to capture startup errors
    print(">>> smoke (3s)")
    _i, o, e = c.exec_command(
        "bash -lc 'cd /home/li/Traumuhr_Raspberry; "
        "export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 SDL_VIDEODRIVER=wayland; "
        "timeout 3 python3 -m traumuhr --windowed' ; echo EXIT:$?",
        timeout=20,
    )
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))

    print(">>> background fullscreen")
    # detach properly
    _i, o, e = c.exec_command(
        "nohup bash /home/li/run_traumuhr.sh >/tmp/traumuhr_nohup.out 2>&1 & echo PID:$!; sleep 1; "
        "pgrep -af 'python3 -m traumuhr' || true; tail -30 /tmp/traumuhr.log || true",
        timeout=20,
    )
    time.sleep(0.2)
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
