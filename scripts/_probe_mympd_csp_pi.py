#!/usr/bin/env python3
import os
import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    r"""
curl -sI http://127.0.0.1:8081/ | tr -d '\r' | grep -iE 'content-security|content-type|service-worker|x-'
echo '---'
curl -sI http://127.0.0.1:8081/custom.js | tr -d '\r' | head -25
echo '---'
curl -s http://127.0.0.1:8081/ | tr -d '\r' | grep -iE 'Content-Security|meta http-equiv|custom.js' | head -20
echo '---'
ls /usr/share/mympd/htdocs 2>/dev/null | head -20
find /usr/share/mympd -name 'custom*' 2>/dev/null | head
# try putting a file next to custom.js path that mympd serves
ls -la /var/lib/mympd/config/
""",
    timeout=25,
)
print(o.read().decode("utf-8", "replace"))
c.close()
