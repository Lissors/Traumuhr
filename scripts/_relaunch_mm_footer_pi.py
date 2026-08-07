#!/usr/bin/env python3
from __future__ import annotations
import os

import base64
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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

# Diagnose environment first
diag = r"""
set +e
echo USER=$(whoami) UID=$(id -u)
ls -la /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh
systemctl --user status traum-multimedia.service 2>&1 | head -20 || true
systemctl --user list-units --type=service --all 2>&1 | grep -iE 'traum|mympd|multi|kiosk|chrom' || true
ls /run/user/1000 2>&1 | head -20
echo WAYLAND=$(ls /run/user/1000/wayland-* 2>/dev/null)
loginctl show-user li -p State -p Linger 2>&1 || true
pgrep -a chromium || echo no_chromium
pgrep -af session.py || echo no_session
"""
_, o, e = c.exec_command(diag, timeout=25)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))

# Soft reload path: touch custom + nginx, hard-reload chromium if present
remote = r"""
set -euo pipefail
# Ensure custom files visible
curl -sI http://127.0.0.1:8081/custom.css | tr -d '\r' | grep -iE 'HTTP|cache|etag|last' || true
# Try user-service restart paths
if systemctl --user cat traum-multimedia.service >/dev/null 2>&1; then
  systemctl --user restart traum-multimedia.service
  echo restarted_user_service
elif [ -x /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh ]; then
  export XDG_RUNTIME_DIR=/run/user/1000
  export WAYLAND_DISPLAY=wayland-0
  export DISPLAY=:0
  pkill -f 'traum-chromium-mm' || true
  pkill -f '/multimedia/session.py' || true
  sleep 1
  setsid /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh >/tmp/traum-mm-launch.log 2>&1 < /dev/null &
  sleep 3
  echo launched_via_script
else
  echo no_launch_path
fi
sleep 1
pgrep -af 'chromium|session.py|launch_kiosk' || echo still_none
tail -20 /tmp/traum-mm-launch.log 2>/dev/null || true
echo RELAUNCH_DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(45)
chan.exec_command(f"bash -lc 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
