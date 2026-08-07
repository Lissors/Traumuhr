#!/usr/bin/env python3
import os
"""Deploy menu.py Fix (Fullscreen + Netz nach Child) und Hub neu starten."""
import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = Path(__file__).resolve().parents[1]
PASS = "piin"
menu = (REPO / "hub" / "menu.py").read_text(encoding="utf-8").replace("\r\n", "\n")
assert "_restore_after_child" in menu
assert "_ensure_fullscreen" in menu

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
with sftp.file("/home/li/Traumuhr_Raspberry/hub/menu.py", "w") as f:
    f.write(menu)
sftp.close()
print("put menu.py")

remote = r"""
set -euo pipefail
grep -c _restore_after_child /home/li/Traumuhr_Raspberry/hub/menu.py
pkill -f '/hub/menu.py' 2>/dev/null || true
pkill -f 'multimedia/session.py' 2>/dev/null || true
pkill -f traum-chromium-mm 2>/dev/null || true
rm -f /run/user/1000/traum-menu-hold /run/user/1000/traum-launch-target || true
sleep 0.7
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
export DISPLAY=:0
export XCURSOR_THEME=traum-invisible
export XCURSOR_SIZE=32
nohup bash /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh >/tmp/traum-hub-restart.log 2>&1 &
echo started=$!
sleep 1.8
pgrep -af 'hub/menu.py'
grim /tmp/traum-screen.png
ls -la /tmp/traum-screen.png
# nmcli sanity
nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device | head -5
"""
_, o, e = c.exec_command(remote, timeout=40)
print(o.read().decode("utf-8", "replace") + e.read().decode("utf-8", "replace"))
time.sleep(0.3)
sftp = c.open_sftp()
local = REPO / "scripts" / "_traum-screen.png"
sftp.get("/tmp/traum-screen.png", str(local))
sftp.close()
print("screenshot", local)
c.close()
