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

def run(cmd: str) -> None:
    print(">>", cmd[:80])
    _, o, e = c.exec_command(cmd, timeout=20)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        print(out, end="" if out.endswith("\n") else "\n")
    if err:
        print("ERR", err)

run("pkill -9 -f traumuhr/run_web.py; echo kill_done")
time.sleep(0.7)
run(
    "nohup env PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo started_$!"
)
time.sleep(1.3)
run("pgrep -af run_web.py || echo NO_WEB")
run("curl -s -m 3 -o /dev/null -w 'api=%{http_code}\n' http://127.0.0.1:8080/api/status")
run("grep -c 'Nur am Pi' /var/www/traumuhr/sounds.html")
run("grep -c CMD_PATH /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py")
run("pkill -f '[-]m traumuhr'; echo pkill_traum; printf 'traumuhr\n' > /run/user/1000/traum-launch-target; echo flag")
print("DONE")
c.close()
