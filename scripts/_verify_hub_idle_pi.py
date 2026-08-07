#!/usr/bin/env python3
import os
import sys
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
cmd = r"""
grep -c _arm_idle_auto_traumuhr /home/li/Traumuhr_Raspberry/hub/menu.py
pgrep -af hub/menu.py || echo MENU_NONE
pgrep -af 'python3 -m traumuhr' || echo UHR_NONE
# Hub ggf. neu starten falls tot
if ! pgrep -f hub/menu.py >/dev/null; then
  export XDG_RUNTIME_DIR=/run/user/1000
  export WAYLAND_DISPLAY=wayland-0
  export DISPLAY=:0
  nohup bash /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh >/tmp/traum-hub-restart.log 2>&1 &
  sleep 2
  pgrep -af hub/menu.py || echo MENU_STILL_NONE
fi
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
