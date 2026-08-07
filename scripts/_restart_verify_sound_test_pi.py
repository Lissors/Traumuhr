#!/usr/bin/env python3
"""Hard-restart traum-web and verify sound-test status API."""
from __future__ import annotations
import os

import time

import paramiko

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

print("=== before ===")
print(sh("pgrep -af run_web.py || true"))
print(sh(env + "systemctl --user stop traum-web.service; sleep 0.5; "
         "pkill -f '/traumuhr/run_web.py' || true; sleep 0.5; "
         "pgrep -af run_web.py || echo no_run_web"))
print(sh(env + "systemctl --user start traum-web.service"))
time.sleep(2.0)
print("=== after ===")
print("active:", sh(env + "systemctl --user is-active traum-web.service"))
print(sh("pgrep -af run_web.py || true"))
print(sh(env + "systemctl --user status traum-web.service --no-pager -l | head -40"))

print("stopall:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.0)
# clear any leftover chime
print("start:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))
saw = False
for i in range(10):
    time.sleep(0.5)
    st = sh("curl -sS http://127.0.0.1:8080/api/audioStatus")
    stj = sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus")
    print(f"t+{(i+1)*0.5:.1f} {st!r} {stj}")
    if st.strip() == "true" or '"busy": true' in stj:
        saw = True
        break
print("saw_busy", saw)
print("stop:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.5)
print("after", sh("curl -sS http://127.0.0.1:8080/api/audioStatus"),
      sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus"))
print("file", sh("cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json"))

# rapid queue race
print("=== rapid start/stop ===")
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'; "
         "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.5)
print("queued_status", sh("curl -sS http://127.0.0.1:8080/api/audioStatus"))

print("=== tick ===")
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'"))
time.sleep(1.5)
print("tick", sh("curl -sS http://127.0.0.1:8080/api/audioStatus"),
      sh("cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json"))
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.2)
print("tick_after", sh("curl -sS http://127.0.0.1:8080/api/audioStatus"),
      sh("cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json"))
print("DONE")
c.close()
