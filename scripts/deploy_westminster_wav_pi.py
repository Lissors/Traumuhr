#!/usr/bin/env python3
"""Copy Audacity WAVs to Pi westminster + deploy chime.py (WAV support)."""
from __future__ import annotations
import os

import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SRC = Path(r"F:\Eigene Dateien\desktop\Traumuhr_Sounds\Westminster")
ROOT = Path(__file__).resolve().parents[1]
HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE_DIR = "/home/li/Traumuhr_Raspberry/assets/sounds/clock/westminster"
FILES = [
    "001_viertel.wav",
    "002_halb.wav",
    "003_dreiviertel.wav",
    "004_stunde.wav",
    "005_stundengong.wav",
]


def main() -> int:
    # also keep a local copy under project assets
    local = ROOT / "assets" / "sounds" / "clock" / "westminster"
    local.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        s = SRC / name
        if not s.is_file():
            print("MISSING", s)
            return 1
        dest = local / name
        dest.write_bytes(s.read_bytes())
        print("local", dest, dest.stat().st_size)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    _, o, _ = c.exec_command(f"mkdir -p {REMOTE_DIR}", timeout=15)
    o.read()

    sftp = c.open_sftp()
    sftp.put(str(ROOT / "traumuhr" / "chime.py"), "/home/li/Traumuhr_Raspberry/traumuhr/chime.py")
    for name in FILES:
        remote = f"{REMOTE_DIR}/{name}"
        print("put", name)
        sftp.put(str(SRC / name), remote)
    # remove old wiki mp3s so wav wins cleanly
    for name in (
        "001_viertel.mp3",
        "002_halb.mp3",
        "003_dreiviertel.mp3",
        "004_stunde.mp3",
        "005_stundengong.mp3",
    ):
        try:
            sftp.remove(f"{REMOTE_DIR}/{name}")
            print("removed old", name)
        except OSError:
            pass
    sftp.close()

    _, o, e = c.exec_command(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        f"ls -la {REMOTE_DIR}; "
        "systemctl --user restart traumuhr.service; sleep 1; "
        "systemctl --user is-active traumuhr.service",
        timeout=30,
    )
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print(err[:500])
    c.close()
    print("DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
