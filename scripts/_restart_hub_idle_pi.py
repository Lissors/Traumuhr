#!/usr/bin/env python3
import os
import sys
import time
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


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    text = (out + (("\n" + err) if err.strip() else "")).rstrip()
    print(text)
    return text


run("pkill -f '/home/li/Traumuhr_Raspberry/hub/menu.py' || true")
run("pkill -f 'multimedia/session.py' || true")
run("pkill -f '/usr/bin/python3 -m traumuhr' || true")
time.sleep(1.2)
run(
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export WAYLAND_DISPLAY=wayland-0; "
    "export DISPLAY=:0; "
    "export XCURSOR_THEME=traum-invisible; "
    "export XCURSOR_SIZE=32; "
    "nohup bash /home/li/Traumuhr_Raspberry/hub/pi_kiosk.sh "
    ">/tmp/traum-hub-restart.log 2>&1 & echo pid=$!"
)
time.sleep(2.5)
run("pgrep -af '/home/li/Traumuhr_Raspberry/hub/menu.py' || echo MENU_NONE")
run("tail -30 /tmp/traum-hub-restart.log || true")
c.close()
print("DONE")
