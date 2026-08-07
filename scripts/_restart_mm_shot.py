#!/usr/bin/env python3
import os
import base64
import sys
import time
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

remote = r"""
set -euo pipefail
export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0
# stop mm
pkill -f '/multimedia/session.py' || true
pkill -f 'traum-chromium-mm' || true
pkill -f 'chromium.*8081' || true
sleep 0.8
rm -rf /tmp/traum-chromium-mm
mkdir -p /tmp/traum-chromium-mm
# start via launch script if present
if [ -x /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh ]; then
  nohup /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh >/tmp/traum-mm-launch.log 2>&1 &
else
  PY=/home/li/Traumuhr_Raspberry/hub/.venv/bin/python3
  [ -x "$PY" ] || PY=/usr/bin/python3
  nohup "$PY" /home/li/Traumuhr_Raspberry/multimedia/session.py >/tmp/traum-mm-launch.log 2>&1 &
fi
sleep 4
pgrep -af 'session.py|chromium' | head -10
ls -la /tmp/traum-screen.png 2>/dev/null || true
"""
b64 = base64.b64encode(remote.encode()).decode()
_, o, e = c.exec_command(f"echo {b64} | base64 -d | bash")
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace")[:1000])

time.sleep(3)
_, o, _ = c.exec_command(
    "export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 DISPLAY=:0; "
    "grim /tmp/traum-screen.png; ls -la /tmp/traum-screen.png; "
    "pgrep -af chromium | head -5"
)
print(o.read().decode("utf-8", "replace"))
sftp = c.open_sftp()
sftp.get("/tmp/traum-screen.png", str(ROOT / "scripts" / "_traum-screen.png"))
sftp.close()
c.close()
print("shot ok", (ROOT / "scripts" / "_traum-screen.png").stat().st_size)
