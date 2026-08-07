#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    r"""
grep -n 'custom.css\|Cache-Control\|proxy_hide' /etc/nginx/sites-available/mympd-kiosk | head -40
echo '---'
curl -sI http://127.0.0.1:8081/custom.css | head -20
echo '---8082---'
curl -sI http://127.0.0.1:8082/custom.css | head -15
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
c.close()
