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
echo '=== nginx traum ==='
grep -n -A3 -E 'traum|8099|location' /etc/nginx/sites-available/mympd-kiosk /etc/nginx/sites-enabled/* 2>/dev/null | head -80
echo '=== direct 8099 ==='
curl -s http://127.0.0.1:8099/song.json; echo
curl -s -o /dev/null -w 'now8099=%{http_code}\n' http://127.0.0.1:8099/now.json
echo '=== traum-now ==='
systemctl --user status traum-now.service --no-pager -l 2>&1 | head -25 || true
ps -u li -o pid,cmd | grep traum-now | grep -v grep || true
echo '=== css snippet ==='
curl -s http://127.0.0.1:8081/custom.css | tr '{}' '\n' | grep -i marquee | head -5
curl -s http://127.0.0.1:8081/custom.css | grep -o 'bottom:[^;]*' | head
""",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
