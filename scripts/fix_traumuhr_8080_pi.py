#!/usr/bin/env python3
"""Restore Traumuhr :8080 so /uhr works (fix 502)."""
from __future__ import annotations
import os

import base64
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

remote = r"""
set -euo pipefail
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
export DISPLAY=:0
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus

# Traumuhr starten (Hub-Launcher)
printf 'traumuhr\n' > /run/user/1000/traum-launch-target
curl -s -m 3 -X POST http://127.0.0.1:8083/goto \
  -H 'Content-Type: application/json' \
  -d '{"app":"traumuhr"}' || true

# warten bis :8080 da ist
for i in 1 2 3 4 5 6 7 8 9 10; do
  if ss -lptn 2>/dev/null | grep -q ':8080'; then
    break
  fi
  sleep 0.7
done

echo listen=$(ss -lptn 2>/dev/null | grep 8080 || echo NONE)
echo uhr=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/uhr || echo fail)
echo portal=$(curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1/uhr || echo fail)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
_, o, e = c.exec_command(f"echo {b64} | base64 -d | bash", timeout=40)
print(o.read().decode("utf-8", "replace"))
err = e.read().decode("utf-8", "replace")
if err.strip():
    print(err)
c.close()
