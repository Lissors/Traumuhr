#!/usr/bin/env python3
"""Inspect how the Pi keeps time without network."""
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
set -e
echo '=== timedatectl ==='
timedatectl status || true
echo '=== date ==='
date
echo '=== fake-hwclock ==='
dpkg -l fake-hwclock 2>/dev/null | tail -1 || true
systemctl is-enabled fake-hwclock-load.service 2>/dev/null || true
systemctl is-enabled fake-hwclock-save.service 2>/dev/null || true
ls -la /etc/fake-hwclock.data 2>/dev/null || true
cat /etc/fake-hwclock.data 2>/dev/null || true
echo '=== rtc ==='
ls -la /dev/rtc* 2>/dev/null || echo 'no /dev/rtc'
timedatectl show -p TimeUSec -p RTCTimeUSec -p CanNTP -p NTP -p NTPSynchronized 2>/dev/null || true
echo '=== chrony/systemd-timesyncd ==='
systemctl is-active systemd-timesyncd 2>/dev/null || true
systemctl is-active chrony 2>/dev/null || true
timedatectl timesync-status 2>/dev/null || true
"""
    _i, o, e = c.exec_command(cmd, timeout=30)
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
