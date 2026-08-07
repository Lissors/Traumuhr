#!/usr/bin/env python3
"""Copy assets/vid/*.mp4 to Pi."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"


def main() -> int:
    if not PASS:
        print("Set TRAUMUHR_PI_PASS", file=sys.stderr)
        return 2
    local_dir = ROOT / "assets" / "vid"
    files = sorted(local_dir.glob("dial*.mp4"))
    if not files:
        print("No dial*.mp4 in", local_dir, file=sys.stderr)
        return 1
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    c.exec_command(f"mkdir -p {REMOTE}/assets/vid", timeout=20)
    sftp = c.open_sftp()
    for f in files:
        rpath = f"{REMOTE}/assets/vid/{f.name}"
        print(f"put {f.name} ({f.stat().st_size // 1024} KB)")
        sftp.put(str(f), rpath)
    # also refresh config.py so default video resolves
    sftp.put(str(ROOT / "traumuhr" / "config.py"), f"{REMOTE}/traumuhr/config.py")
    sftp.close()
    # restart app
    _i, o, e = c.exec_command(
        "pkill -f 'python3 -m traumuhr' || true; "
        "nohup bash /home/li/run_traumuhr.sh >/tmp/traumuhr_nohup.out 2>&1 & "
        "sleep 1; pgrep -af 'python3 -m traumuhr' || true",
        timeout=20,
    )
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    print(f"SYNC_OK ({len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
