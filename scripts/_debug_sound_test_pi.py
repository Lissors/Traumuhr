#!/usr/bin/env python3
"""Debug sound-test deploy on Pi."""
from __future__ import annotations
import os

import time

import paramiko

PASS = "piin"
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)

print("web active:", sh(env + "systemctl --user is-active traum-web.service"))
print("grep web testStopAll:", sh("grep -n testStopAll /home/li/Traumuhr_Raspberry/traumuhr/web.py"))
print("grep web read_test:", sh("grep -n read_test_status /home/li/Traumuhr_Raspberry/traumuhr/web.py"))
print("run_web cwd/cmdline:", sh("ps -fp $(pgrep -f 'run_web.py') -o args= 2>/dev/null | head -5"))
print("web mtime:", sh("stat -c '%y %n' /home/li/Traumuhr_Raspberry/traumuhr/web.py"))

# force restart web hard
print(sh(env + "systemctl --user restart traum-web.service"))
time.sleep(2.5)
print("web after:", sh(env + "systemctl --user is-active traum-web.service"))
print("pid:", sh("pgrep -af run_web.py"))

print("stopall:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
print("start:", sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))

for i in range(10):
    time.sleep(0.5)
    st = sh("curl -sS http://127.0.0.1:8080/api/audioStatus")
    stj = sh("curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus")
    status_file = sh(
        "ls -la /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json 2>/dev/null; "
        "cat /home/li/Traumuhr_Raspberry/assets/alarm_test_status.json 2>/dev/null; "
        "ls -la /home/li/Traumuhr_Raspberry/assets/alarm_cmd.txt 2>/dev/null; "
        "cat /home/li/Traumuhr_Raspberry/assets/alarm_cmd.txt 2>/dev/null"
    )
    print(f"--- t+{(i+1)*0.5:.1f}s status={st!r} json={stj}")
    if status_file:
        print(status_file)

print("display:", sh("pgrep -af '[-]m traumuhr'"))
print("chime take_cmds:", sh("grep -n take_cmds /home/li/Traumuhr_Raspberry/traumuhr/chime.py | head"))
print("publish in chime:", sh("grep -n publish_test_status /home/li/Traumuhr_Raspberry/traumuhr/chime.py | head"))

# Does display import from installed path?
print(
    sh(
        "python3 - <<'PY'\n"
        "import sys\n"
        "sys.path.insert(0,'/home/li/Traumuhr_Raspberry')\n"
        "from traumuhr import alarm_cfg, chime\n"
        "print('STATUS', alarm_cfg.STATUS_PATH)\n"
        "print('has take_cmds', hasattr(alarm_cfg,'take_cmds'))\n"
        "print('has publish', hasattr(alarm_cfg,'publish_test_status'))\n"
        "PY"
    )
)

c.close()
