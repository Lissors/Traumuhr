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
_, o, _ = c.exec_command(
    r"""
set -e
mpc play >/dev/null 2>&1 || true
sleep 0.4
echo "1_after_play=$(mpc status | head -1 | tr '\n' ' ')"
curl -s -X POST http://127.0.0.1:8081/traum/clear >/dev/null
sleep 0.3
echo "2_after_clear=$(mpc status | head -1 | tr '\n' ' ')"
# should still be playing (or at least not forced stopped by clear)
curl -s -X POST http://127.0.0.1:8081/traum/stop >/dev/null
sleep 0.3
echo "3_after_stop=$(mpc status | head -3 | tr '\n' ' | ')"
"""
)
print(o.read().decode("utf-8", "replace"))
c.close()
