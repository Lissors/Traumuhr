#!/usr/bin/env python3
import os
import sys
import time
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
time.sleep(2)
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
ps -u li -o pid,cmd | grep -E 'hub/menu|session.py|labwc' | grep -v grep
echo ---
grep -n '_disconnect_spotify\|traum/clear' /home/li/Traumuhr_Raspberry/multimedia/session.py | head
echo ---
grep -n 'traum/clear' /home/li/Traumuhr_Raspberry/hub/menu.py | head
curl -s -o /dev/null -w 'clear=%{http_code}\n' http://127.0.0.1:8081/traum/clear
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
