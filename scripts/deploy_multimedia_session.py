#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REMOTE = "/home/li/Traumuhr_Raspberry/multimedia/session.py"

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    local = ROOT / "multimedia" / "session.py"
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
    sftp.put(str(local), REMOTE)
    sftp.close()
    print(f"deployed {REMOTE} ({local.stat().st_size} bytes)", flush=True)
    print("Multimedia einmal neu starten (Zurück → Multimedia).", flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
