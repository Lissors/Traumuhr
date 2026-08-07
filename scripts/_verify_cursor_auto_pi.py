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
echo -n custom_cursor_none=; curl -s http://127.0.0.1:8081/custom.css | grep -c 'cursor: none' || true
echo
echo -n custom_cursor_auto=; curl -s http://127.0.0.1:8081/custom.css | grep -c 'cursor: auto' || true
echo
echo -n js=; curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*'
echo
echo -n cover_js_cursor=; curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=19' | grep -c 'cursor:auto'
echo
""",
    timeout=20,
)
print(o.read().decode())
c.close()
