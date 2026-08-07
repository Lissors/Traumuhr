#!/usr/bin/env python3
"""Deploy DIAL_X/PEND_X=-3 (circles 3px left) and relaunch Traumuhr display."""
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
assert "DIAL_X, DIAL_Y = -3, 0" in text
assert "PEND_X, PEND_Y = -3, DIAL_SIZE" in text
assert "(297, 300)" in text
assert "(297, 812)" in text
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
    "print('DIAL_X', config.DIAL_X); "
    "print('PEND_X', config.PEND_X); "
    "print('TOP_C', config.PASSEPARTOUT_TOP_C); "
    "print('BOT_C', config.PASSEPARTOUT_BOT_C); "
    "print('PIVOT', config.PEND_PIVOT); "
    "print('REST', config.PEND_REST); "
    "assert config.DIAL_X == -3 and config.PEND_X == -3; "
    "assert config.PASSEPARTOUT_TOP_C == (297.0, 300.0); "
    "assert config.PASSEPARTOUT_BOT_C[0] == 297.0; "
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
    "grep -nE 'DIAL_X|PEND_X|PASSEPARTOUT_TOP_C|PASSEPARTOUT_BOT_C' "
    "/home/li/Traumuhr_Raspberry/traumuhr/config.py | head -20"
)
c.close()
print("DONE")
