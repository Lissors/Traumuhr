#!/usr/bin/env python3
import os
import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=15,
    allow_agent=False,
    look_for_keys=False,
)
cmds = [
    "grep -n request_cmd /home/li/Traumuhr_Raspberry/traumuhr/web.py | sed -n '1,25p'",
    "grep -nE '_ALARM_MAX_RING_S|Auto-Aus|alarm_ring_since' /home/li/Traumuhr_Raspberry/traumuhr/chime.py | sed -n '1,25p'",
    "python3 -c \"import ast; ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/web.py').read()); ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/chime.py').read()); print('syntax_ok')\"",
]
for cmd in cmds:
    print("===", cmd[:90])
    _, o, e = c.exec_command(cmd, timeout=20)
    print(o.read().decode("utf-8", "replace")[:2000])
    err = e.read().decode("utf-8", "replace")
    if err:
        print("ERR", err[:400])
c.close()
