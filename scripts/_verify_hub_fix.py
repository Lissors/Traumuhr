#!/usr/bin/env python3
import os
import sys
from pathlib import Path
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
cmds = [
    "pgrep -af hub/menu.py; echo exit:$?",
    "tail -30 /tmp/traum-hub-restart.log; echo ---; tail -8 /tmp/traum_hub.log",
    "export XDG_RUNTIME_DIR=/run/user/1000; export WAYLAND_DISPLAY=wayland-0; export DISPLAY=:0; grim /tmp/traum-screen.png; ls -la /tmp/traum-screen.png",
    "nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device",
    "grep -n _ensure_fullscreen /home/li/Traumuhr_Raspberry/hub/menu.py | head",
]
for cmd in cmds:
    print("===", cmd[:80])
    _, o, e = c.exec_command(cmd, timeout=25)
    print(o.read().decode("utf-8", "replace") + e.read().decode("utf-8", "replace"))

sftp = c.open_sftp()
local = Path(r"F:\Eigene Dateien\desktop\Traumuhr_Raspberry\scripts\_traum-screen.png")
sftp.get("/tmp/traum-screen.png", str(local))
sftp.close()
c.close()
print("saved", local)
