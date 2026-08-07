#!/usr/bin/env python3
"""Deploy centered geometry (DIAL/PEND x=0, TOP_D=600) and relaunch Traumuhr."""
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
assert "DIAL_X, DIAL_Y = 0, 0" in text
assert "PEND_X, PEND_Y = 0, DIAL_SIZE" in text
assert "PASSEPARTOUT_TOP_D = 600" in text
assert "(300, 300)" in text
assert "(300, 812)" in text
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
    if out:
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
    "print('TOP_D', config.PASSEPARTOUT_TOP_D); "
    "print('BOT_D', config.PASSEPARTOUT_BOT_D); "
    "print('TOP_C', config.PASSEPARTOUT_TOP_C); "
    "print('BOT_C', config.PASSEPARTOUT_BOT_C); "
    "print('PIVOT', config.PEND_PIVOT); "
    "print('REST', config.PEND_REST); "
    "assert config.DIAL_X == 0 and config.PEND_X == 0; "
    "assert config.PASSEPARTOUT_TOP_D == 600; "
    "assert config.PASSEPARTOUT_BOT_D == 350; "
    "assert config.PASSEPARTOUT_TOP_C == (300.0, 300.0); "
    "assert config.PASSEPARTOUT_BOT_C[0] == 300.0; "
    "assert config.PEND_PIVOT == (300.0, 300.0); "
    "assert config.PEND_REST[0] == 300.0; "
    "print('remote_ok')\""
)

run("rm -f /run/user/1000/traum-menu-hold")
run("pkill -f '/usr/bin/python3 -m traumuhr' || true")
time.sleep(0.5)
run(
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "chmod 644 /run/user/1000/traum-launch-target; "
    "echo display_relaunch"
)

up = False
for i in range(8):
    time.sleep(1.5)
    out = run("pgrep -af '[-]m traumuhr' || true")
    lines = [
        ln
        for ln in out.splitlines()
        if ("-m traumuhr" in ln or "m traumuhr" in ln)
        and "run_web" not in ln
        and "pgrep" not in ln
        and "bash -c" not in ln
    ]
    if lines:
        print("UP after", i + 1, "polls:", lines[0][:140])
        up = True
        break
if not up:
    run("curl -s -m 3 'http://127.0.0.1:8083/launch?app=traumuhr' || true")
    time.sleep(3)
    run("pgrep -af '[-]m traumuhr' || true")

run(
    "systemctl --user restart traum-web.service 2>/dev/null "
    "|| pkill -f 'run_web.py' || true; echo traum_web_restarted"
)
time.sleep(1.5)
run("pgrep -af 'run_web|traum-web' || true")
run(
    "curl -s -m 3 -o /dev/null -w 'web=%{http_code}\\n' "
    "http://127.0.0.1:8080/api/status || true"
)
run(
    "curl -s -m 3 -o /dev/null -w 'live=%{http_code}\\n' "
    "http://127.0.0.1:8080/live || true"
)
run(
    "grep -nE 'DIAL_X|PEND_X|PASSEPARTOUT_TOP_D|PASSEPARTOUT_TOP_C|PASSEPARTOUT_BOT_C' "
    "/home/li/Traumuhr_Raspberry/traumuhr/config.py | head -20"
)
c.close()
print("DONE")
