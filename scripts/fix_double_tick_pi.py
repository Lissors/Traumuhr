#!/usr/bin/env python3
"""Kill duplicate python -m traumuhr (double second tick)."""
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
cmd = r"""
set -eu
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
echo '=== unit ==='
systemctl --user cat traumuhr.service 2>/dev/null | head -35 || true
echo '=== before ==='
pgrep -af '[-]m traumuhr' || true
# Alle Display-Instanzen außer der neuesten beenden
mapfile -t pids < <(pgrep -f '[-]m traumuhr($| )' || true)
echo "count=${#pids[@]}"
if [ "${#pids[@]}" -gt 1 ]; then
  keep="${pids[-1]}"
  for p in "${pids[@]}"; do
    if [ "$p" != "$keep" ]; then
      echo "kill $p"
      kill "$p" 2>/dev/null || true
    fi
  done
  sleep 0.6
fi
echo '=== after ==='
pgrep -af '[-]m traumuhr' || echo none
echo '=== sinks ==='
pactl list short sink-inputs 2>/dev/null | head || true
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
err = e.read().decode("utf-8", "replace")
if err.strip():
    print(err)
c.close()
