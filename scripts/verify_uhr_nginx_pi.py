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
# sudo via stdin
cmd = (
    "echo piin | sudo -S -p '' bash -lc "
    "'grep -n uhr /etc/nginx/sites-enabled/* 2>/dev/null | head -40; "
    "echo ===; curl -sI http://127.0.0.1/uhr | head -15; echo ===; "
    "curl -s http://127.0.0.1/uhr | grep -c text-align || true; "
    "grep -c \"text-align: center\" /var/www/traumuhr/uhr.html || true; "
    "ps aux | grep -E \"[w]eb.py|[t]raumuhr\" | head -10'"
)
stdin, stdout, stderr = c.exec_command(cmd)
print(stdout.read().decode("utf-8", "replace"))
err = stderr.read().decode("utf-8", "replace")
if err.strip():
    print("ERR:", err)
c.close()
