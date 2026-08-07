#!/usr/bin/env python3
"""Deploy PASSEPARTOUT_TOP_D=597 and relaunch Traumuhr display."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
text = (ROOT / "traumuhr" / "config.py").read_text(encoding="utf-8").replace("\r\n", "\n")
assert "PASSEPARTOUT_TOP_D = 597" in text
assert "DIAL_X, DIAL_Y = -3, 0" in text
assert "(297, 300)" in text
print("local_ok")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    return out


with c.open_sftp() as sftp:
    with sftp.file("/tmp/config.py", "w") as f:
        f.write(text)
print("uploaded")

run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc "
    "'install -m 644 -o li -g li /tmp/config.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/config.py; echo installed'"
)

run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr import config; "
    "print('TOP_D', config.PASSEPARTOUT_TOP_D); "
    "print('TOP_C', config.PASSEPARTOUT_TOP_C); "
    "print('VIDEO', config.VIDEO_SIZE); "
    "print('DIAL_SIZE', config.DIAL_SIZE); "
    "assert config.PASSEPARTOUT_TOP_D == 597; "
    "assert config.PASSEPARTOUT_TOP_C == (297.0, 300.0); "
    "assert config.VIDEO_SIZE == 600; "
    "print('remote_ok')\""
)

run(
    "pkill -f '/usr/bin/python3 -m traumuhr' || true; "
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "echo display_relaunch"
)
time.sleep(3.5)
run("pgrep -af '/usr/bin/python3 -m traumuhr' || true")
run(
    "grep -nE 'PASSEPARTOUT_TOP_D|PASSEPARTOUT_TOP_C|DIAL_X|VIDEO_SIZE' "
    "/home/li/Traumuhr_Raspberry/traumuhr/config.py | head -20"
)
c.close()
print("DONE")
