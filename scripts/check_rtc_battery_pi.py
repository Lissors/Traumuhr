#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    cmd = r"""
echo '=== rtc ==='
ls -la /dev/rtc* 2>/dev/null || true
ls /sys/class/rtc/rtc0/ 2>/dev/null || true
for f in name date time since_epoch; do
  printf '%s: ' "$f"
  cat "/sys/class/rtc/rtc0/$f" 2>/dev/null || echo n/a
done
echo '=== power_supply ==='
ls /sys/class/power_supply/ 2>/dev/null || echo none
for d in /sys/class/power_supply/*; do
  [ -e "$d" ] || continue
  echo "--- $(basename "$d") ---"
  for f in type present online status capacity voltage_now manufacturer model_name; do
    if [ -e "$d/$f" ]; then
      printf '%s=' "$f"
      cat "$d/$f" 2>/dev/null
      echo
    fi
  done
done
echo '=== dmesg rtc/batt ==='
dmesg 2>/dev/null | grep -iE 'rtc|battery|rpi-rtc|pmic' | tail -40 || true
"""
    _i, o, e = c.exec_command(cmd, timeout=25)
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
