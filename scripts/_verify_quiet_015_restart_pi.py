#!/usr/bin/env python3
"""Finish restart + verify after quiet 1% (×0.15) deploy."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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


def run(cmd: str, t: int = 40) -> str:
    print(">>", cmd[:100])
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    if out:
        print(out)
    return out


# Verify curve still present (files already installed)
run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr.alarm_cfg import pct_to_gain, make_scaled_sound; "
    "print([(p,round(pct_to_gain(p),6)) for p in (1,2,40,50,100)]); "
    "assert abs(pct_to_gain(1)-0.001571)<1e-4; "
    "assert abs(pct_to_gain(2)-0.010965)<1e-4; "
    "assert abs(pct_to_gain(40)-0.063096)<1e-4; "
    "assert abs(pct_to_gain(50)-0.1)<1e-9; "
    "assert pct_to_gain(100)==1.0; "
    "assert callable(make_scaled_sound); "
    "print('curve_ok')\""
)
run(
    "grep -n -- '-0.7 + 1.7' "
    "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html "
    "/var/www/traumuhr/sounds.html"
)

# Restart web carefully (pkill, not systemctl hang)
run("pkill -9 -f traumuhr/run_web.py || true; echo kill_web")
time.sleep(0.8)
run(
    "nohup env PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo started_web_$!"
)
time.sleep(1.5)
run("pgrep -af run_web.py || echo NO_WEB")
run("curl -s -m 3 -o /dev/null -w 'web=%{http_code}\\n' http://127.0.0.1:8080/api/status || true")

# Relaunch display app (loads new alarm_cfg)
run("rm -f /run/user/1000/traum-menu-hold")
run("pkill -f '/usr/bin/python3 -m traumuhr' || true")
time.sleep(0.6)
run(
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "chmod 644 /run/user/1000/traum-launch-target; "
    "echo display_relaunch"
)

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
        print("UP after", i + 1, "polls:", lines[0][:120])
        break
else:
    print("still down — hub launch")
    run(
        "curl -s -m 3 'http://127.0.0.1:8083/launch?app=traumuhr' || true"
    )
    time.sleep(3)
    run("pgrep -af '[-]m traumuhr' || true")

run("ss -ltnp | grep -E '8080|8083' || true")
# alarm.json untouched check: mtime shouldn't matter; just confirm we didn't write it
run(
    "find /home/li/Traumuhr_Raspberry -maxdepth 2 -name alarm.json -printf '%p %TY-%Tm-%Td %TH:%TM\\n' 2>/dev/null || "
    "ls -la /home/li/Traumuhr_Raspberry/vid/../alarm.json 2>/dev/null || "
    "ls -la /home/li/alarm.json 2>/dev/null || echo alarm_json_search_done"
)
print("DONE")
c.close()
