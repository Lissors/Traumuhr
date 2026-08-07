#!/usr/bin/env python3
"""Fix MPD silence: PipeWire-only output, restart, verify position advances."""
from __future__ import annotations

import base64
import os
import sys
import time
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REMOTE = "/home/li/Traumuhr_Raspberry"

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REMOTE_SCRIPT = r"""
set -e
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export MPD_HOST=127.0.0.1 MPD_PORT=6600

echo '=== EDID ==='
ls -l /lib/firmware/edid/1024x600_audio.bin 2>/dev/null || echo 'EDID missing'
grep -o 'drm.edid_firmware=[^ ]*' /boot/firmware/cmdline.txt 2>/dev/null || true

systemctl --user restart traumuhr-mpd
sleep 2
systemctl --user is-active traumuhr-mpd
mpc outputs

mpc stop || true
mpc clear || true
f=$(find /home/li/Traumuhr_Raspberry/assets/music -type f \( -iname '*.mp3' -o -iname '*.wav' -o -iname '*.flac' -o -iname '*.m4a' \) 2>/dev/null | head -1)
echo "TESTFILE=$f"
if [ -n "$f" ]; then
  rel=${f#/home/li/Traumuhr_Raspberry/assets/music/}
  mpc add "$rel"
fi
mpc volume 90
mpc play
sleep 4
echo '=== status ==='
mpc status
echo '=== log ==='
# fresh silence warnings?
grep -E 'silence|error|exception|output' /tmp/mpd-traumuhr.log | tail -20 || true
wpctl get-volume @DEFAULT_AUDIO_SINK@ || true
"""


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    sftp.put(str(ROOT / "multimedia" / "mpd.conf"), f"{REMOTE}/multimedia/mpd.conf")
    sftp.close()

    b64 = base64.b64encode(REMOTE_SCRIPT.encode()).decode()
    _, o, _ = c.exec_command(
        f"bash -lc 'echo {b64} | base64 -d | bash'",
        timeout=90,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)

    time.sleep(5)
    _, o2, _ = c.exec_command(
        "export MPD_HOST=127.0.0.1 XDG_RUNTIME_DIR=/run/user/$(id -u); "
        "mpc status; echo ---; "
        "tail -25 /tmp/mpd-traumuhr.log | grep -E 'silence|output|player|error' || tail -10 /tmp/mpd-traumuhr.log",
        timeout=30,
        get_pty=True,
    )
    print("=== +5s ===", flush=True)
    print(o2.read().decode("utf-8", "replace"), flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
