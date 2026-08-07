#!/usr/bin/env python3
import os
import sys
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
_, o, e = c.exec_command(
    "cat /home/li/run_traumuhr.sh; echo '---'; pgrep -af 'hub/menu.py|run_traumuhr|[-]m traumuhr' || true",
    timeout=15,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
