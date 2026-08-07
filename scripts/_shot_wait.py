#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
for i in range(20):
    _, o, _ = c.exec_command("pgrep -af 'chromium.*8081' | head -2")
    txt = o.read().decode("utf-8", "replace").strip()
    print(f"try {i}: {txt[:120]!r}")
    if "chromium" in txt:
        break
    time.sleep(1)
time.sleep(2.5)
_, o, _ = c.exec_command(
    "export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0; "
    "rm -f /tmp/traum-screen.png; grim /tmp/traum-screen.png; "
    "ls -la /tmp/traum-screen.png; "
    "curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=29' | grep -c traumChromeCss"
)
print(o.read().decode("utf-8", "replace"))
sftp = c.open_sftp()
sftp.get(
    "/tmp/traum-screen.png",
    str(Path(__file__).resolve().parents[1] / "scripts" / "_traum-screen.png"),
)
sftp.close()
c.close()
print("ok")
