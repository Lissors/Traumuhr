#!/usr/bin/env python3
from __future__ import annotations
import os

import time
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)

print("unit:", sh(env + "systemctl --user cat traum-web.service | head -50"))
print("pids:", sh("pgrep -af run_web || true"))
print("listen 8080:", sh("ss -ltnp | grep 8080 || netstat -ltnp 2>/dev/null | grep 8080 || true"))

print("--- kill ---")
print(sh(env + "systemctl --user stop traum-web.service; echo stopped"))
time.sleep(0.8)
print(sh("kill -9 476269 2>/dev/null; sleep 0.3; pkill -9 -f traumuhr/run_web.py; sleep 0.5; pgrep -af run_web || echo none"))
print("port after kill:", sh("ss -ltnp | grep 8080 || echo free"))

print(sh(env + "systemctl --user start traum-web.service; echo started"))
time.sleep(2.5)
print("active:", sh(env + "systemctl --user is-active traum-web.service"))
print("pids:", sh("pgrep -af run_web || true"))
print("stopall:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
print("json idle:", sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))

print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))
for i in range(8):
    time.sleep(0.5)
    st = sh("curl -sS http://127.0.0.1:8080/api/audioStatus")
    stj = sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus")
    print(f"{(i+1)*0.5:.1f} {st!r} {stj}")
    if st.strip() == "true":
        break
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.3)
print("after", sh("curl -sS http://127.0.0.1:8080/api/audioStatus"),
      sh("cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json"))
c.close()
