#!/usr/bin/env python3
import os
import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
# put latest files again
sftp = c.open_sftp()
from pathlib import Path
ROOT = Path(r"F:\Eigene Dateien\desktop\Traumuhr_Raspberry")
sftp.put(str(ROOT / "multimedia" / "session.py"), "/home/li/Traumuhr_Raspberry/multimedia/session.py")
sftp.put(str(ROOT / "hub" / "menu.py"), "/home/li/Traumuhr_Raspberry/hub/menu.py")
sftp.close()
_, o, e = c.exec_command(
    r"""
pkill -f 'traum-chromium-mm' || true
pkill -f 'multimedia/session.py' || true
sleep 0.3
pkill -f 'hub/menu.py' || true
sleep 0.8
""",
    timeout=20,
)
print("kill:", o.read().decode(), e.read().decode())
time.sleep(1)
_, o, e = c.exec_command(
    r"""
WD=wayland-0
[ -S /run/user/1000/wayland-0 ] || WD=wayland-1
nohup env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=$WD HUB_FULLSCREEN=1 \
  /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh >/tmp/traum-hub-restart.log 2>&1 &
sleep 2
ps -u li -o pid,cmd | grep -E 'hub/menu|session.py' | grep -v grep
tail -5 /tmp/traum-hub-restart.log 2>/dev/null || true
""",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
