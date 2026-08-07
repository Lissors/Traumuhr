#!/usr/bin/env python3
"""Play USB track + radio; verify position advances (no silence)."""
from __future__ import annotations

import base64
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()

SCRIPT = r"""
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export MPD_HOST=127.0.0.1 MPD_PORT=6600

: > /tmp/mpd-traumuhr.log

mpc stop
mpc clear
# relative path under music_directory
track=$(find /home/li/Traumuhr_Raspberry/assets/music/USB -type f \( -iname '*.mp3' -o -iname '*.m4a' \) 2>/dev/null | head -1)
echo "TRACK=$track"
if [ -n "$track" ]; then
  rel=${track#/home/li/Traumuhr_Raspberry/assets/music/}
  echo "REL=$rel"
  mpc add "$rel"
fi
mpc add 'https://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3?aggregator=web'
mpc outputs
mpc volume 95
mpc play 1
sleep 2
echo '=== t=2s ==='
mpc status
sleep 5
echo '=== t=7s ==='
mpc status
echo '=== log ==='
cat /tmp/mpd-traumuhr.log
echo '=== silence count ==='
grep -c silence /tmp/mpd-traumuhr.log || echo 0
wpctl status | sed -n '/Audio/,/Video/p' | head -35
"""


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=os.environ.get("TRAUMUHR_PI_PASS", "piin"),
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    b64 = base64.b64encode(SCRIPT.encode()).decode()
    _, o, _ = c.exec_command(
        f"bash -lc 'echo {b64} | base64 -d | bash'",
        timeout=90,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
