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
find /usr -name 'mympd*' -type d 2>/dev/null | head
find / -path '*mympd*htdocs*' -type d 2>/dev/null | head
dpkg -L mympd 2>/dev/null | grep -E 'footer|index|\.js$' | head -40
echo '---'
# from running process
ls -la /var/lib/mympd/ 2>/dev/null | head
curl -s http://127.0.0.1:8081/ | tr '"' '\n' | grep -iE 'footer|Title|Artist' | head -40
""",
    timeout=40,
)
print(o.read().decode("utf-8", "replace")[:5000])
c.close()
