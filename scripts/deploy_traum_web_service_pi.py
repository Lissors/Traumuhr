#!/usr/bin/env python3
"""Install systemd --user traum-web.service (always-on :8080, Restart=always)."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
assert (ROOT / "traumuhr" / "run_web.py").is_file()

unit = """[Unit]
Description=Traumuhr Web API always-on (:8080)
After=network.target

[Service]
Type=simple
WorkingDirectory=/home/li/Traumuhr_Raspberry
Environment=PYTHONPATH=/home/li/Traumuhr_Raspberry
Environment=TRAUMUHR_WEB_PORT=8080
ExecStart=/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py
Restart=always
RestartSec=2

[Install]
WantedBy=default.target
"""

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
with sftp.file("/tmp/traum-web.service", "w") as f:
    f.write(unit)
sftp.close()

def run(cmd: str, t: int = 25) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    return (out + err).strip()

print(run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc '"
    "install -m 644 /tmp/traum-web.service /home/li/.config/systemd/user/traum-web.service; "
    "chown li:li /home/li/.config/systemd/user/traum-web.service; "
    "loginctl enable-linger li; echo unit_ok'"
))

env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)
# alten Prozess stoppen, dann enable
print(run(env + "pkill -f 'traumuhr/run_web.py' || true; sleep 0.5; echo killed"))
print(run(env + "systemctl --user daemon-reload && systemctl --user enable traum-web.service && echo enabled", t=40))
print(run(env + "systemctl --user restart traum-web.service && sleep 1 && systemctl --user is-active traum-web.service", t=40))
time.sleep(0.5)
print(run("ss -lptn | grep 8080 | head -1 || echo NONE"))
print(run(
    "curl -s -o /dev/null -w 'upload=%{http_code}\\n' "
    "-F 'file=@/etc/hostname;filename=svc-probe.txt' "
    "'http://127.0.0.1/api/sd/upload?dir=/sounds'; "
    "rm -f /home/li/Traumuhr_Raspberry/assets/sounds/svc-probe.txt"
))
print("DONE")
c.close()
