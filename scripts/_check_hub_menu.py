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
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
export WAYLAND_DISPLAY=wayland-0
systemctl --user status traumuhr.service --no-pager -l | head -25
echo ===
tail -n 30 /tmp/traum_hub.log
echo ===
pgrep -af 'hub/menu.py|[-]m traumuhr|run_web' || true
# if menu dead, start once
if ! pgrep -f 'hub/menu.py' >/dev/null; then
  echo starting_menu
  nohup bash /home/li/run_traumuhr.sh >/tmp/traum_hub_manual.log 2>&1 &
  sleep 2
fi
pgrep -af 'hub/menu.py|[-]m traumuhr' || true
"""
_, o, e = c.exec_command(cmd, timeout=25)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
