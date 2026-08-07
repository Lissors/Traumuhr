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
cmd = r"""
echo piin | sudo -S -p '' bash -lc '
ls -la /var/www/traumuhr/portrait.png /var/www/traumuhr/index.html
echo === nginx tail ===
tail -n 40 /etc/nginx/sites-enabled/traumuhr-gateway
echo === curl ===
curl -sI http://127.0.0.1/portrait.png | tr -d "\r"
curl -sI http://127.0.0.1/ | tr -d "\r" | head -12
'
"""
stdin, stdout, stderr = c.exec_command(cmd)
print(stdout.read().decode("utf-8", "replace"))
err = stderr.read().decode("utf-8", "replace")
if err.strip():
    print("ERR:", err)
c.close()
