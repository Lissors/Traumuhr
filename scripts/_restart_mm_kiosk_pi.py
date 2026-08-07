#!/usr/bin/env python3
import os
import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    r"""
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
pkill -f traum-chromium-mm || true
pkill -f 'chromium.*8081' || true
rm -rf /tmp/traum-chromium-mm/Default/Service\ Worker* \
       /tmp/traum-chromium-mm/Default/Cache \
       /tmp/traum-chromium-mm/Default/Code\ Cache 2>/dev/null || true
sleep 0.5
# relaunch if launch script exists
if [ -x /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh ]; then
  nohup /home/li/Traumuhr_Raspberry/multimedia/launch_kiosk.sh >/tmp/traum-mm-kiosk.log 2>&1 &
  echo relaunched_launch_kiosk
else
  echo no_launch_script
fi
sleep 2
pgrep -af 'traum-chromium|chromium.*8081' | head -3 || echo 'no chromium yet — open Multimedia from hub'
curl -s http://127.0.0.1:8081/traum/now.json | head -c 200; echo
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
c.close()
