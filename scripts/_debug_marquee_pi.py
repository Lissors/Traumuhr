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
echo '=== custom.css marquee ==='
curl -s http://127.0.0.1:8081/custom.css | grep -n traumMarquee | head
echo '=== cover.js marquee ==='
curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=12' | grep -n 'traumMarquee\|setMarquee\|refreshMarquee' | head
echo '=== loader ==='
curl -s http://127.0.0.1:8081/custom.js | grep -o 'traum-cover.js?v=[0-9]*'
echo '=== mpd current ==='
mpc -f '%artist%|%title%|%album%|%file%' current || true
mpc status | head -5
echo '=== chromium ==='
ps -u li -o pid,cmd | grep -E 'traum-chromium|session.py' | grep -v grep || echo none
""",
    timeout=25,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
