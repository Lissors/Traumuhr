#!/usr/bin/env python3
"""Deploy live volume IPC (Web → Display) + alarm.json mtime reload."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def put(remote: str, local: Path) -> None:
    text = local.read_text(encoding="utf-8").replace("\r\n", "\n")
    with c.open_sftp() as sftp:
        with sftp.file(remote, "w") as f:
            f.write(text)


def run(cmd: str, t: int = 20) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    return out


assert "request_live_volume" in (ROOT / "traumuhr" / "alarm_cfg.py").read_text(
    encoding="utf-8"
)
assert "_cache_mtime" in (ROOT / "traumuhr" / "alarm_cfg.py").read_text(encoding="utf-8")
assert "take_live_volume" in (ROOT / "traumuhr" / "chime.py").read_text(encoding="utf-8")

put("/tmp/alarm_cfg.py", ROOT / "traumuhr" / "alarm_cfg.py")
put("/tmp/web.py", ROOT / "traumuhr" / "web.py")
put("/tmp/chime.py", ROOT / "traumuhr" / "chime.py")
put("/tmp/sounds.html", ROOT / "traumuhr" / "webpages" / "sounds.html")
print("put ok")

run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc '"
    "install -m 644 -o li -g li /tmp/alarm_cfg.py /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py; "
    "install -m 644 -o li -g li /tmp/web.py /home/li/Traumuhr_Raspberry/traumuhr/web.py; "
    "install -m 644 -o li -g li /tmp/chime.py /home/li/Traumuhr_Raspberry/traumuhr/chime.py; "
    "install -m 644 -o li -g li /tmp/sounds.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html; "
    "install -m 644 /tmp/sounds.html /var/www/traumuhr/sounds.html; echo installed'"
)

run("pkill -9 -f traumuhr/run_web.py; echo web_killed")
time.sleep(0.5)
run(
    "nohup env PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo web_started"
)
time.sleep(1)
run("pkill -f '[-]m traumuhr($| )'; printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; echo display_relaunch")
run("grep -c request_live_volume /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py")
print("DONE")
c.close()
