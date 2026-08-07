#!/usr/bin/env python3
import os
import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
# PIDs sammeln, dann hard kill (pkill -f matched sonst ggf. die SSH-Shell)
for pat in multimedia/session.py hub/menu.py traum-chromium-mm; do
  pids=$(ps -u li -o pid=,cmd= | grep -F "$pat" | grep -v grep | awk '{print $1}')
  for p in $pids; do
    echo "kill $p ($pat)"
    kill -TERM "$p" 2>/dev/null || true
  done
done
sleep 0.5
for pat in multimedia/session.py hub/menu.py traum-chromium-mm; do
  pids=$(ps -u li -o pid=,cmd= | grep -F "$pat" | grep -v grep | awk '{print $1}')
  for p in $pids; do
    echo "kill -9 $p ($pat)"
    kill -9 "$p" 2>/dev/null || true
  done
done
sleep 0.5
echo 'after kill:'
ps -u li -o pid,cmd | grep -E 'menu|session|chromium' | grep -v grep || echo none
""",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
time.sleep(1)
_, o, e = c.exec_command(
    r"""
WD=wayland-0
[ -S /run/user/1000/wayland-0 ] || WD=wayland-1
nohup env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=$WD HUB_FULLSCREEN=1 \
  /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh >/tmp/traum-hub-restart.log 2>&1 &
disown
sleep 2
echo 'after start:'
ps -u li -o pid,cmd | grep -E 'hub/menu|session.py' | grep -v grep || echo none
tail -8 /tmp/traum-hub-restart.log
""",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
