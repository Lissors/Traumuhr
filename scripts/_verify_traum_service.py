#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
systemctl --user cat traumuhr.service 2>/dev/null | head -40
echo ---
# confirm running menu has clear code path (file mtime vs start)
stat -c '%y %n' /home/li/Traumuhr_Raspberry/hub/menu.py /home/li/Traumuhr_Raspberry/multimedia/session.py
ps -p 4040 -o lstart=,cmd= 2>/dev/null || ps -u li -o pid,lstart,cmd | grep hub/menu | grep -v grep
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
c.close()
