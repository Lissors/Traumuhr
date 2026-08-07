#!/usr/bin/env python3
from __future__ import annotations
import os

import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)

checks = [
    "curl -s http://127.0.0.1:8081/custom.css | tr ';' '\\n' | grep -E 'bottom:25px|traum-footer-h' | head -8",
    "curl -s 'http://127.0.0.1:8081/traum/traum-cover.js?v=40' | grep -n 'bottom:25px\\|bottom\", \"25px\\|4.75rem + 25px' | head -10",
    "curl -s http://127.0.0.1:8081/custom.js | grep -o 'v=[0-9]*' | head -1",
    "pgrep -af 'chromium|session.py|launch_kiosk' | head -20 || true",
]
for cmd in checks:
    print("===", cmd)
    _, o, e = c.exec_command(cmd, timeout=25)
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print("ERR", err)
c.close()
print("VERIFY_OK")
