#!/usr/bin/env python3
from __future__ import annotations
import os

import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
cmd = r"""
export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0
sleep 2
grim /tmp/traum-screen.png
ls -la /tmp/traum-screen.png
"""
_, o, e = c.exec_command(cmd, timeout=20)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
sftp = c.open_sftp()
dest = ROOT / "scripts" / "_traum-screen.png"
sftp.get("/tmp/traum-screen.png", str(dest))
sftp.close()
c.close()
print("shot", dest, dest.stat().st_size)
