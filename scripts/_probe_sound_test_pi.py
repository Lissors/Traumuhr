#!/usr/bin/env python3
"""Probe sound-test IPC / audioStatus on Pi."""
from __future__ import annotations
import os

import time

import paramiko

PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
def sh(c: paramiko.SSHClient, cmd: str, t: int = 25) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

print("=== procs ===")
print(sh(c, "pgrep -af 'traum|python.*traumuhr' | head -30"))
print("=== audioStatus before ===")
print(repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))
print("=== audioInfo ===")
print(sh(c, "curl -sS http://127.0.0.1:8080/api/audioInfo"))

# Find alarm_cmd path
print("=== cmd path ===")
print(
    sh(
        c,
        "python3 - <<'PY'\n"
        "import sys\n"
        "sys.path.insert(0, '/home/li/Traumuhr_Raspberry')\n"
        "from traumuhr import config\n"
        "print(config.VID_DIR.parent / 'alarm_cmd.txt')\n"
        "print(config.VID_DIR.parent / 'alarm.json')\n"
        "PY",
    )
)

print("=== start chime test ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))
time.sleep(0.3)
print("cmd file after start:", sh(c, "ls -la /home/li/Traumuhr_Raspberry/videos/../alarm_cmd.txt 2>/dev/null; find /home/li -name alarm_cmd.txt 2>/dev/null | head -5"))
# wait for display to pick up
for i in range(6):
    time.sleep(0.5)
    st = sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")
    print(f"  t+{0.5*(i+1):.1f}s audioStatus={st!r}")

print("=== rapid triple stop (race) ===")
print(
    sh(
        c,
        "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStop' & "
        "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStop' & "
        "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStop' & "
        "wait; echo done",
    )
)
time.sleep(1.5)
print("audioStatus after stop:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))
print("cmd leftover:", sh(c, "find /home/li -name alarm_cmd.txt 2>/dev/null | head -5; for f in $(find /home/li -name alarm_cmd.txt 2>/dev/null); do echo FILE=$f; cat -A \"$f\"; done"))

print("=== start then immediate stop overwrite ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'"))
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStop'"))
time.sleep(1.2)
print("audioStatus:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))

print("=== tick start/stop ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'"))
time.sleep(2)
print("during tick audioStatus:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStop'"))
time.sleep(1)
print("after tick stop:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))

print("DONE")
c.close()
