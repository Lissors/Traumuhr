#!/usr/bin/env python3
import os
"""Restart multimedia chromium so v=14 + marquee load."""
import sys
import time
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
# Session neu: Hub wartet auf session.py → kill session returns to hub, then reopen is manual
# Besser: nur Chromium killen und session.py neu starten wenn Hub idle
if pgrep -f 'multimedia/session.py' >/dev/null; then
  pkill -9 -f traum-chromium-mm || true
  sleep 0.3
  # session neu starten indem wir session killen — Hub (parent) kommt zurück
  pkill -f 'multimedia/session.py' || true
  sleep 0.5
fi
ps -u li -o pid,cmd | grep -E 'hub/menu|session.py|chromium' | grep -v grep || echo 'hub/session none'
echo song=; curl -s http://127.0.0.1:8081/traum/song.json; echo
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
c.close()
