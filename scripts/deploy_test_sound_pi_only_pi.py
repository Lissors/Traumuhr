#!/usr/bin/env python3
"""Testsounds nur am Pi: Datei-IPC + kein Browser-Audio."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"


def sh(c: paramiko.SSHClient, cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


files = {
    "/tmp/alarm_cfg.py": ROOT / "traumuhr" / "alarm_cfg.py",
    "/tmp/web.py": ROOT / "traumuhr" / "web.py",
    "/tmp/sounds.html": ROOT / "traumuhr" / "webpages" / "sounds.html",
}
for p in files.values():
    t = p.read_text(encoding="utf-8")
    assert "CMD_PATH" in t or "Nur am Pi" in t or "testTickStart" in t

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
for remote, local in files.items():
    with sftp.file(remote, "w") as f:
        f.write(local.read_text(encoding="utf-8").replace("\r\n", "\n"))
sftp.close()
print("put ok")

print(
    sh(
        c,
        f"echo {PASS!r} | sudo -S -p '' bash -lc '"
        "install -m 644 -o li -g li /tmp/alarm_cfg.py /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py; "
        "install -m 644 -o li -g li /tmp/web.py /home/li/Traumuhr_Raspberry/traumuhr/web.py; "
        "install -m 644 -o li -g li /tmp/sounds.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html; "
        "install -m 644 /tmp/sounds.html /var/www/traumuhr/sounds.html; echo installed'",
    )
)

env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)
print(sh(c, env + "systemctl --user restart traum-web.service; echo restarted", t=20))
time.sleep(1.2)
print(sh(c, env + "systemctl --user is-active traum-web.service"))
# Display neu, falls aktiv
print(
    sh(
        c,
        "pgrep -af '[-]m traumuhr' || echo no_display; "
        "pkill -f '[-]m traumuhr($| )' || true; "
        "sleep 0.4; "
        "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
        "echo flag_set",
    )
)
print(
    sh(
        c,
        "grep -c 'Nur am Pi' /var/www/traumuhr/sounds.html; "
        "grep -c CMD_PATH /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py",
    )
)
print("DONE")
c.close()
