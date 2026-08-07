#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
ls -la /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh
cat /tmp/traum-hub-restart.log 2>/dev/null | tail -40
echo '--- try start ---'
WD=wayland-0
[ -S /run/user/1000/wayland-0 ] && echo have-wayland-0
[ -S /run/user/1000/wayland-1 ] && echo have-wayland-1
ls -la /run/user/1000/wayland* 2>/dev/null || true
# start without exec redirect issues
cd /home/li/Traumuhr_Raspberry/hub
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
export HUB_FULLSCREEN=1
export XCURSOR_THEME=traum-invisible
export XCURSOR_SIZE=32
PY=/home/li/Traumuhr_Raspberry/hub/.venv/bin/python3
[ -x "$PY" ] || PY=/usr/bin/python3
nohup "$PY" /home/li/Traumuhr_Raspberry/hub/menu.py --fullscreen >/tmp/traum-hub-restart.log 2>&1 &
echo started_pid=$!
sleep 2
ps -u li -o pid,cmd | grep menu | grep -v grep || echo no-menu
tail -20 /tmp/traum-hub-restart.log
""",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
