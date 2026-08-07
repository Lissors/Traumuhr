#!/usr/bin/env python3
"""Push fixed run script, kill hung netctl, restart clock."""
from __future__ import annotations

import os
import sys
import textwrap
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    run_sh = textwrap.dedent(
        """\
        #!/bin/bash
        export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
        export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
        export SDL_VIDEODRIVER=wayland

        for i in $(seq 1 60); do
          if [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then
            break
          fi
          sleep 0.5
        done

        if command -v wlr-randr >/dev/null 2>&1; then
          wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90 || true
        fi
        if command -v kanshi >/dev/null 2>&1; then
          pgrep -x kanshi >/dev/null || kanshi >/tmp/kanshi.log 2>&1 &
          sleep 0.3
          wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90 || true
        fi

        cd /home/li/Traumuhr_Raspberry || exit 1
        # network ensure runs inside the app; do not block start on netctl
        if pgrep -fx 'python3 -m traumuhr' >/dev/null; then
          exit 0
        fi
        exec python3 -m traumuhr >> /tmp/traumuhr.log 2>&1
        """
    )
    sftp = c.open_sftp()
    for rel in (
        "traumuhr/netctl.py",
        "traumuhr/web.py",
        "traumuhr/app.py",
        "traumuhr/fileserver.py",
        "traumuhr/state.py",
    ):
        local = os.path.join(
            r"F:\Eigene Dateien\desktop\Traumuhr_Raspberry", rel.replace("/", os.sep)
        )
        sftp.put(local, f"/home/li/Traumuhr_Raspberry/{rel}")
        print("put", rel)
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(run_sh)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    sftp.close()

    cmds = [
        "pkill -f 'python3 -m traumuhr' || true",
        "pkill -f run_traumuhr.sh || true",
        "fuser -k 8080/tcp 2>/dev/null || true",
        "sleep 1",
        "nohup bash /home/li/run_traumuhr.sh >/tmp/traumuhr_nohup.out 2>&1 & echo PID:$!",
        "sleep 4",
        "pgrep -afx 'python3 -m traumuhr'; pgrep -af 'python3 -m traumuhr' || true",
        "curl -s http://127.0.0.1:8080/api/getStatus || echo NO_STATUS",
        "tail -20 /tmp/traumuhr.log || true",
    ]
    for cmd in cmds:
        print(">>>", cmd)
        _i, o, e = c.exec_command(cmd, timeout=40)
        time.sleep(0.05)
        sys.stdout.write(o.read().decode("utf-8", "replace"))
        sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
