#!/usr/bin/env python3
"""Quick verify: Pulse fixed 200% while mpc UI% > 0; mpc stays at set value."""
from __future__ import annotations
import os

import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)
cmd = r"""
set -e
ENVU='XDG_RUNTIME_DIR=/run/user/1000 PULSE_SERVER=unix:/run/user/1000/pulse/native DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus'
echo -n 'sync='; systemctl --user is-active traum-volume-sync.service; echo
echo -n 'no_force100='; grep -c 'mpc --quiet volume 100' /usr/local/bin/traum-volume-apply.sh || true; echo
echo -n 'fixed200='; grep -c '200%' /usr/local/bin/traum-volume-apply.sh; echo
mpc volume 20; sleep 0.8
echo -n 'mpc20='; mpc volume
echo -n 'pulse20='; pactl get-sink-volume @DEFAULT_SINK@ | head -1
mpc volume 40; sleep 0.8
echo -n 'mpc40='; mpc volume
echo -n 'pulse40='; pactl get-sink-volume @DEFAULT_SINK@ | head -1
mpc volume 100; sleep 0.8
echo -n 'mpc100='; mpc volume
echo -n 'pulse100='; pactl get-sink-volume @DEFAULT_SINK@ | head -1
m=$(mpc volume | sed -n 's/.*volume: *\([0-9][0-9]*\).*/\1/p')
p=$(pactl get-sink-volume @DEFAULT_SINK@ | head -1 | sed -n 's/.*\/ *\([0-9][0-9]*\)%.*/\1/p' | head -1)
[[ "$m" == "100" ]] || { echo FAIL mpc; exit 1; }
[[ "$p" -ge 195 ]] || { echo FAIL pulse; exit 1; }
p20=$(pactl get-sink-volume @DEFAULT_SINK@ | head -1 | sed -n 's/.*\/ *\([0-9][0-9]*\)%.*/\1/p' | head -1)
# re-check 20 stayed at mpc 20 earlier path; Pulse always 200 when >0
mpc volume 20; sleep 0.5
m20=$(mpc volume | sed -n 's/.*volume: *\([0-9][0-9]*\).*/\1/p')
p20=$(pactl get-sink-volume @DEFAULT_SINK@ | head -1 | sed -n 's/.*\/ *\([0-9][0-9]*\)%.*/\1/p' | head -1)
[[ "$m20" == "20" ]] || { echo FAIL mpc20; exit 1; }
[[ "$p20" -ge 195 ]] || { echo FAIL pulse20; exit 1; }
echo VERIFY_OK
"""
_, o, e = c.exec_command(cmd, timeout=30)
text = o.read().decode("utf-8", "replace")
err = e.read().decode("utf-8", "replace")
print(text)
if err:
    print(err)
c.close()
if "VERIFY_OK" not in text:
    raise SystemExit(1)
